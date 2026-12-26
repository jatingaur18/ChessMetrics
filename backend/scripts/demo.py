"""Run the whole app with no MongoDB: in-memory database + API on :5000 + a
background worker (Chess.com sync, Stockfish analysis, puzzle mining, stats).

    python -m backend.scripts.demo                     # then dev-login with any Chess.com username
    python -m backend.scripts.demo --max-games 30      # smaller import, faster demo
    python -m backend.scripts.demo game.pgn            # also seed games from PGN files

Dev-login (VITE_DEV_LOGIN=1) with a real Chess.com username imports that player's
latest games and analyses them live; the frontend shows the progress. Players of
seeded PGN games get demo users too. Nothing is persisted when the process exits.
"""
import argparse
import datetime as dt
import os
import threading
import time

import chess.pgn
import mongomock


def _time_class(tc):
    """Chess.com buckets by base + 40*increment: <180s bullet, <600s blitz, else rapid."""
    from ..analysis.clocks import parse_time_control
    base, inc = parse_time_control(tc)
    if base is None:
        return "daily"
    total = base + 40 * inc
    return "bullet" if total < 180 else "blitz" if total < 600 else "rapid"


def seed(db, paths):
    n = 0
    for path in paths:
        with open(path) as f:
            while (game := chess.pgn.read_game(f)) is not None:
                n += 1
                h = game.headers
                sides = {}
                for color in ("white", "black"):
                    name = h.get(color.capitalize(), color)
                    pid = f"chesscom:demo-{name.lower()}"
                    sides[color] = {"player_id": pid, "username": name,
                                    "rating": int(h.get(f"{color.capitalize()}Elo", "1500") or 1500)}
                    db.players.update_one({"_id": pid}, {"$setOnInsert": {
                        "platform": "chesscom", "username": name, "username_lower": name.lower(),
                        "ratings": {}, "sync": {"status": "idle"}}}, upsert=True)
                res = h.get("Result", "*")
                winner = {"1-0": "white", "0-1": "black"}.get(res)
                sides["white"]["result"] = "win" if winner == "white" else ("agreed" if not winner else "resigned")
                sides["black"]["result"] = "win" if winner == "black" else ("agreed" if not winner else "resigned")
                db.games.insert_one({
                    "_id": f"chesscom:demo{n}", "platform": "chesscom", "url": h.get("Link"), "pgn": str(game),
                    "time_control": h.get("TimeControl"), "time_class": _time_class(h.get("TimeControl")), "rules": "chess", "rated": True,
                    "end_time": dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2, hours=n),
                    "analysis_priority": 2, "analysis_rank": n,
                    "analysis_state": {"status": "pending"}, **sides,
                    "result": {"winner": winner, "termination": "resign" if winner else "agreed"},
                    "chesscom_accuracies": None})
    return n


class _LockedCursor:
    """Cursor proxy: chained calls run under the lock; iteration reads everything at once."""

    def __init__(self, cur, lock):
        self._cur, self._lock = cur, lock

    def __getattr__(self, name):
        attr = getattr(self._cur, name)
        if not callable(attr):
            return attr

        def call(*a, **k):
            with self._lock:
                r = attr(*a, **k)
            return self if r is self._cur else r
        return call

    def __iter__(self):
        with self._lock:
            return iter(list(self._cur))


class _Locked:
    """mongomock isn't thread-safe; the API threads and the worker thread share one
    database, so every call goes through one lock. Engine searches happen between
    calls, outside the lock, so the API stays responsive while games are analysed."""

    def __init__(self, obj, lock):
        self._obj, self._lock = obj, lock

    def __getitem__(self, name):
        return _Locked(self._obj[name], self._lock)

    def __getattr__(self, name):
        attr = getattr(self._obj, name)
        if isinstance(attr, mongomock.Collection):
            return _Locked(attr, self._lock)
        if not callable(attr):
            return attr

        def call(*a, **k):
            with self._lock:
                r = attr(*a, **k)
                if isinstance(r, mongomock.collection.Cursor):
                    return _LockedCursor(r, self._lock)
                if name == "aggregate":
                    return list(r)
                return r
        return call


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgns", nargs="*", help="optional PGN files to seed")
    ap.add_argument("--nodes", type=int, default=60_000, help="engine nodes per position")
    ap.add_argument("--max-games", type=int, default=50, help="games imported per Chess.com player")
    ap.add_argument("--port", type=int, default=5000)
    a = ap.parse_args()
    for k in ("PASS1_NODES", "PASS1_NODES_FAST"):
        os.environ.setdefault(k, str(a.nodes))
    os.environ.setdefault("PASS2_NODES", str(a.nodes * 5))
    os.environ["HISTORY_MAX_GAMES"] = str(a.max_games)
    os.environ["PRIORITY_RECENT_GAMES"] = str(min(20, a.max_games))
    os.environ["DEV_LOGIN"] = "1"

    from .. import config, db as dbmod, workers   # after env so config picks it up
    from ..app import create_app
    from ..db import ensure_indexes

    if not config.STOCKFISH_PATH:
        raise SystemExit("Stockfish not found: run `python -m backend.scripts.get_stockfish` first.")
    raw = mongomock.MongoClient(tz_aware=True).db
    ensure_indexes(raw)
    raw.users.drop_indexes()   # mongomock lacks unique multikey indexes
    db = _Locked(raw, threading.RLock())
    dbmod.set_db(db)
    n = seed(db, a.pgns)
    for p in db.players.find():
        db.users.insert_one({"linked_players": [p["_id"]], "primary_player": p["_id"],
                             "settings": {"daily_new_cards": 15}})
    if n:
        print(f"seeded {n} games from PGN; players: "
              + ", ".join(p["username"] for p in db.players.find()), flush=True)

    threading.Thread(target=workers.loop, kwargs={"idle_sleep": 1.0}, daemon=True, name="worker").start()
    print(f"worker running (Stockfish at {config.STOCKFISH_PATH}, {a.nodes} nodes/position, "
          f"up to {a.max_games} games per player).", flush=True)
    print("Frontend: cd client && set VITE_DEV_LOGIN=1 && npm run dev, then dev-login with a Chess.com username.",
          flush=True)
    create_app(db=db, testing=True).run(port=a.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
