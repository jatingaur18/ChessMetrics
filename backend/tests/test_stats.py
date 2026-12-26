import copy
import datetime as dt
import json

import pytest
from flask import Flask

from backend import config
from backend.analysis.game import analyse_game
from backend.api import stats as stats_api
from backend.stats import plan as plan_mod
from backend.stats.compute import compute_player_stats, stats_player_job
from backend.tests.fakes import SCHOLARS_MATE, FakeEvaluator

A, B, C = "chesscom:A", "chesscom:B", "chesscom:C"
T0 = dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)


@pytest.fixture
def app(db):
    """The full app once every blueprint exists; until then just ours, configured like create_app."""
    try:
        from backend.app import create_app
        return create_app(db=db, testing=True)
    except ImportError:
        from backend import db as dbmod
        from backend.api.common import JSONProvider
        a = Flask(__name__)
        a.json_provider_class = JSONProvider
        a.json = JSONProvider(a)
        a.config.update(SECRET_KEY="test", TESTING=True)
        dbmod.set_db(db)
        a.register_blueprint(stats_api.bp)
        return a


# -- builders -------------------------------------------------------------------

def row(ply, judgement=None, loss=None, phase="middlegame", clock_pct=None, win_after=50.0, san=None,
        move_time=None, accuracy=None):
    loss = loss if loss is not None else {None: 0.0, "inaccuracy": 6.0, "mistake": 12.0, "blunder": 20.0}[judgement]
    return {"ply": ply, "color": "white" if ply % 2 else "black", "san": san or f"m{ply}", "loss": loss,
            "accuracy": accuracy if accuracy is not None else max(0.0, 100 - 3 * loss),
            "judgement": judgement, "label": judgement or "good", "phase": phase, "clock_pct": clock_pct,
            "move_time": move_time, "win_after": win_after, "is_book": False}


def rows_n(n, **kw):
    return [row(p, **kw) for p in range(1, n + 1)]


def _deep(base, over):
    for k, v in over.items():
        if v and isinstance(v, dict) and isinstance(base.get(k), dict):   # {} replaces
            _deep(base[k], v)
        else:
            base[k] = v
    return base


def add_game(db, gid, white=A, black=B, winner="white", tc="blitz", rows=None, end_time=None,
             termination="resign", chesscom=None, **analysis):
    rows = rows if rows is not None else rows_n(20)
    a = {"accuracy": {"white": 80.0, "black": 70.0}, "post_book_accuracy": {"white": 78.0, "black": 68.0},
         "phases": {"middle_ply": 11, "end_ply": None,
                    "accuracy": {"opening": {"white": 90.0, "black": 85.0},
                                 "middlegame": {"white": 75.0, "black": 65.0}}},
         "opening": {"eco": "B90", "name": "Sicilian Defense: Najdorf Variation", "family": "Sicilian Defense",
                     "variation": "Najdorf Variation", "subvariation": None},
         "book_exit_ply": 4, "left_book_by": "white", "eval_at_middlegame": 0, "endgame": None,
         "peaks": {c: {"max_win": 60.0, "min_win": 40.0, "reached_winning": False, "reached_losing": False}
                   for c in ("white", "black")},
         "counts": {"white": {"good": 10}, "black": {"good": 10}},
         "analysed_at": T0, "mined": {"white": True, "black": True}}
    _deep(a, copy.deepcopy(analysis))
    gid = f"chesscom:{gid}"
    db.games.insert_one({
        "_id": gid, "url": f"https://chess.com/game/{gid}", "time_class": tc, "time_control": "180+2",
        "rules": "chess", "end_time": end_time or T0,
        "white": {"player_id": white, "username": white[-1], "rating": 1500},
        "black": {"player_id": black, "username": black[-1], "rating": 1400},
        "result": {"winner": winner, "termination": termination},
        "chesscom_accuracies": chesscom,
        "analysis_state": {"status": "done", "version": config.ANALYSIS_VERSION}, "analysis": a})
    db.game_moves.insert_one({"_id": gid, "version": config.ANALYSIS_VERSION, "moves": rows})
    return gid


def add_mistake(db, gid, ply, player=A, kind="missed_tactic", motifs=("fork",), loss=20.0, judgement="blunder"):
    db.mistakes.insert_one({"_id": f"{gid}:{ply}", "game_id": gid, "ply": ply, "player_id": player,
                            "kind": kind, "motifs": list(motifs), "loss": loss, "judgement": judgement})


def no_nan(doc):
    json.dumps(doc, default=str, allow_nan=False)


# -- tests ----------------------------------------------------------------------

def test_only_players_own_moves_are_counted(db):
    rows = rows_n(20)
    for r in rows:
        if r["color"] == "black" and r["ply"] in (12, 14):
            r.update(judgement="blunder", loss=20.0)
    add_game(db, "g1", rows=rows)
    a = compute_player_stats(db, A)["overview"]["all"]
    b = compute_player_stats(db, B)["overview"]["all"]
    assert a["moves"] == 10 and b["moves"] == 10
    assert a["blunders_per_100"] == 0
    assert b["blunders_per_100"] == 20.0
    assert compute_player_stats(db, B)["phases"]["all"]["middlegame"]["blunders_per_100"] == 20.0


def test_shared_game_seen_from_each_side(db):
    for i in range(3):
        add_game(db, f"g{i}", eval_at_middlegame=200, chesscom={"white": 82.0, "black": 65.0})
    sa, sb = compute_player_stats(db, A), compute_player_stats(db, B)
    oa, ob = sa["overview"]["all"], sb["overview"]["all"]
    assert (oa["wins"], oa["losses"], oa["accuracy"], oa["opponent_accuracy"]) == (3, 0, 80.0, 70.0)
    assert (ob["wins"], ob["losses"], ob["accuracy"], ob["opponent_accuracy"]) == (0, 3, 70.0, 80.0)
    assert ob["best_games"][0]["color"] == "black" and ob["best_games"][0]["opponent"]["username"] == "A"
    assert oa["chesscom_accuracy"]["chesscom"] == 82.0 and ob["chesscom_accuracy"]["chesscom"] == 65.0
    fa = sa["openings"]["all"]["white"]["family"][0]
    fb = sb["openings"]["all"]["black"]["family"][0]
    assert sa["openings"]["all"]["black"]["family"] == [] and sb["openings"]["all"]["white"]["family"] == []
    assert fa["eval_at_middlegame"]["cp"] == 200 and fb["eval_at_middlegame"]["cp"] == -200
    assert fa["eval_at_middlegame"]["win"] > 50 > fb["eval_at_middlegame"]["win"]
    assert (fa["score_pct"], fb["score_pct"]) == (100.0, 0.0)
    assert (fa["opening_accuracy"], fb["opening_accuracy"]) == (90.0, 85.0)


def test_time_class_filtering(db):
    add_game(db, "b1", tc="blitz")
    add_game(db, "b2", tc="blitz", winner="black")
    add_game(db, "r1", tc="rapid", winner=None, termination="agreed")
    s = compute_player_stats(db, A)
    assert s["games_by_time_class"] == {"all": 3, "bullet": 0, "blitz": 2, "rapid": 1, "daily": 0}
    assert (s["overview"]["rapid"]["games"], s["overview"]["rapid"]["draws"]) == (1, 1)
    assert (s["overview"]["blitz"]["wins"], s["overview"]["blitz"]["losses"]) == (1, 1)
    assert s["overview"]["bullet"]["games"] == 0 and s["overview"]["bullet"]["accuracy"] is None
    no_nan(s)


def test_opening_grouping_and_deviation(db):
    def op(var, eco="B90"):
        return {"eco": eco, "name": f"Sicilian Defense: {var}", "family": "Sicilian Defense", "variation": var}
    sans = ["e4", "c5", "Nf3", "d6", "d4", "cxd4"]
    for i in range(3):
        rows = rows_n(20)
        for r, s in zip(rows, sans):
            r["san"] = s
        add_game(db, f"n{i}", rows=rows, opening=op("Najdorf Variation"), book_exit_ply=4, left_book_by="white")
    add_game(db, "d1", opening=op("Dragon Variation", "B70"), book_exit_ply=5, left_book_by="black")
    for i in range(2):
        add_game(db, f"f{i}", opening={"eco": "C00", "name": "French Defense", "family": "French Defense",
                                       "variation": None})
    w = compute_player_stats(db, A)["openings"]["all"]["white"]
    assert [e["family"] for e in w["family"]] == ["Sicilian Defense"]       # French has n < 3
    sic = w["family"][0]
    assert sic["games"] == 4 and len(sic["example_games"]) == 3
    assert [(e["variation"], e["games"]) for e in w["variation"]] == [("Najdorf Variation", 3), ("", 2)]
    dev = sic["deviation"]
    assert (dev["san"], dev["count"], dev["move_number"], dev["color"]) == ("d4", 3, 3, "white")
    assert dev["fen"].startswith("rnbqkbnr/pp2pppp/3p4/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w")
    # Black left book only in d1: only that exit counts for B
    dev_b = compute_player_stats(db, B)["openings"]["all"]["black"]["family"][0]["deviation"]
    assert (dev_b["san"], dev_b["count"], dev_b["color"], dev_b["fen"]) == ("m6", 1, "black", None)


def test_phase_reached_counts(db):
    eg_rows = rows_n(10, phase="opening") + [row(p, phase="middlegame") for p in range(11, 21)] + \
        [row(p, phase="endgame") for p in range(21, 31)]
    add_game(db, "e", rows=eg_rows, phases={"end_ply": 21, "accuracy": {"endgame": {"white": 60.0, "black": 50.0}}},
             endgame={"type": "rook", "signature": "KRPvKR", "start_ply": 21})
    add_game(db, "m")
    add_game(db, "o", rows=rows_n(8, phase="opening"),
             phases={"middle_ply": None, "end_ply": None, "accuracy": {}})
    ph = compute_player_stats(db, A)["phases"]["all"]
    assert [ph[p]["reached"] for p in ("opening", "middlegame", "endgame")] == [3, 2, 1]
    assert [ph[p]["ended_here"] for p in ("opening", "middlegame", "endgame")] == [1, 1, 1]
    assert ph["endgame"]["accuracy"] == 60.0
    assert ph["opening"]["accuracy"] == round((90 + 90 + 80) / 3, 1)   # unsplit game -> game accuracy
    assert ph["trend"][0]["month"] == "2026-03"


def test_conversion_and_saves(db):
    def peaks(rw=False, rl=False, mx=90.0):
        return {"white": {"max_win": mx, "min_win": 10.0, "reached_winning": rw, "reached_losing": rl}}
    eg_win = [row(p, phase="middlegame") for p in range(1, 21)] + \
        [row(p, phase="endgame", win_after=(85.0 if p % 2 else 15.0)) for p in range(21, 31)]
    eg = {"phases": {"end_ply": 21, "accuracy": {"endgame": {"white": 70.0, "black": 50.0}}},
          "endgame": {"type": "rook", "signature": "KRvK", "start_ply": 21}}
    add_game(db, "won", rows=eg_win, peaks=peaks(rw=True), **eg)
    add_game(db, "blown", winner=None, termination="agreed", peaks=peaks(rw=True), end_time=T0 + dt.timedelta(1))
    add_game(db, "flag", winner="black", termination="timeout", peaks=peaks(rw=True))
    add_game(db, "saved", winner=None, termination="repetition", peaks=peaks(rl=True))
    add_game(db, "lost", winner="black", peaks=peaks(rl=True))
    e = compute_player_stats(db, A)["endgames"]["all"]
    assert e["conversion"] == {"reached_winning": 2, "won": 1, "rate": 50.0, "excluded_time_terminations": 1}
    assert e["saves"] == {"reached_losing": 2, "saved": 1, "rate": 50.0, "excluded_time_terminations": 0}
    assert [g["game_id"] for g in e["blown_games"]] == ["chesscom:blown"]
    assert [g["game_id"] for g in e["blown_on_time"]] == ["chesscom:flag"]
    assert e["endgame_conversion"] == {"reached_winning": 1, "won": 1, "rate": 100.0}
    rook = e["types"][0]
    assert (rook["type"], rook["games"], rook["accuracy"], rook["conversion"]["rate"]) == ("rook", 1, 70.0, 100.0)
    # Black (B) was losing in the endgame of "won" and lost: no save
    assert compute_player_stats(db, B)["endgames"]["all"]["endgame_saves"] == \
        {"reached_losing": 1, "saved": 0, "rate": 0.0}


def test_awareness_and_luck(db):
    j = {2: "blunder", 4: "mistake", 5: "inaccuracy", 7: "blunder", 8: "blunder", 9: "mistake"}
    add_game(db, "t", rows=[row(p, judgement=j.get(p)) for p in range(1, 11)])
    ta = compute_player_stats(db, A)["tactics"]["all"]
    tb = compute_player_stats(db, B)["tactics"]["all"]
    # A: B erred at 2, 4, 8; A's replies 3 (clean), 5 (inaccuracy), 9 (mistake) -> 1 of 3 punished
    assert ta["awareness"] == {"opportunities": 3, "punished": 1, "pct": 33.3}
    # A erred at 7, 9; B replied 8 (blunder: unpunished), 10 (clean: punished)
    assert ta["luck"] == {"own_errors": 2, "unpunished": 1, "pct": 50.0}
    assert tb["awareness"] == {"opportunities": 2, "punished": 1, "pct": 50.0}
    assert tb["luck"] == {"own_errors": 3, "unpunished": 2, "pct": 66.7}


def test_mistake_motifs_and_weakness_gating(db):
    gids = [add_game(db, f"g{i}", end_time=T0 + dt.timedelta(hours=i)) for i in range(15)]
    for i, gid in enumerate(gids[:14]):
        add_mistake(db, gid, 11, motifs=("fork", "hangingPiece"), loss=10.0 + i)
    add_mistake(db, gids[0], 13, kind="allowed_tactic", motifs=("pin",))
    add_mistake(db, gids[0], 14, player=B, motifs=("skewer",))          # B's mistake: not A's
    s = compute_player_stats(db, A)
    tac = s["tactics"]["all"]
    assert [m["motif"] for m in tac["missed"]] == ["fork", "hangingPiece"]
    assert tac["missed"][0]["count"] == 14 and tac["missed"][0]["examples"][0] == f"{gids[13]}:11"
    assert tac["allowed"][0]["motif"] == "pin" and tac["hanging_piece_blunders"]["count"] == 14
    assert not [w for w in s["weaknesses"]["all"] if w["kind"] == "motif_missed"]   # 14 < 15

    add_mistake(db, gids[14], 11, motifs=("fork",), loss=30.0)
    s = compute_player_stats(db, A)
    ws = {w["id"]: w for w in s["weaknesses"]["all"]}
    w = ws["motif_missed:fork"]
    assert w["sample"] == 15 and w["value"] == 10.0 and w["baseline"] == 0.4   # 15 per 150 own moves
    assert w["evidence"][0] == f"{gids[14]}:11" and w["ci"][0] <= w["value"] <= w["ci"][1]
    assert w["priority"] > 0 and "motif_missed:hangingPiece" not in ws
    item = s["plan"]["all"]["items"][0]
    assert item["weakness_id"] == "motif_missed:fork"
    assert {"label": "Lichess fork puzzles", "url": "https://lichess.org/training/fork"} in item["links"]
    assert item["own_filter"] == {"motif": "fork", "kind": "missed_tactic"}
    no_nan(s)


def test_opening_weakness_needs_eight_games(db):
    for i in range(10):    # wins with a different opening set the colour baseline
        add_game(db, f"w{i}", opening={"family": "Italian Game", "variation": None})
    for i in range(7):
        add_game(db, f"l{i}", winner="black", opening={"family": "Bird Opening", "variation": None})
    ids = lambda: [w["id"] for w in compute_player_stats(db, A)["weaknesses"]["all"]]
    assert "opening:white:Bird Opening" not in ids()
    add_game(db, "l7", winner="black", opening={"family": "Bird Opening", "variation": None})
    assert "opening:white:Bird Opening" in ids()


def test_real_analysis_shapes_and_job(db):
    res = analyse_game(SCHOLARS_MATE, FakeEvaluator())
    gid = "chesscom:sm"
    res["summary"]["analysed_at"] = T0
    db.games.insert_one({"_id": gid, "time_class": "rapid", "time_control": "600", "end_time": T0,
                         "white": {"player_id": A, "rating": 1200}, "black": {"player_id": B, "rating": 1200},
                         "result": {"winner": "white", "termination": "checkmate"},
                         "analysis_state": {"status": "done"}, "analysis": res["summary"]})
    db.game_moves.insert_one({"_id": gid, "moves": res["moves"]})
    db.games.insert_one({"_id": "chesscom:pending", "white": {"player_id": A}, "black": {"player_id": B},
                         "analysis_state": {"status": "running"}})
    assert stats_player_job(db, {"payload": {"player_id": A}}, None) == {"games_analysed": 1}
    s = db.player_stats.find_one({"_id": A})
    assert s["overview"]["rapid"]["moves"] == 4 and s["overview"]["all"]["wins"] == 1
    b = compute_player_stats(db, B)
    assert b["overview"]["all"]["moves"] == 3 and b["overview"]["all"]["losses"] == 1
    assert b["time"]["all"]["games_with_clock"] == 1
    no_nan(s)
    no_nan(b)


def test_empty_player(db):
    s = compute_player_stats(db, C)
    assert s["games_analysed"] == 0 and s["weaknesses"]["all"] == [] and s["plan"]["all"]["items"] == []
    assert s["openings"]["all"]["white"] == {"games": 0, "family": [], "variation": []}
    assert all(a["score"] is None for a in s["skills"]["all"]["areas"])
    no_nan(s)


def test_puzzle_sampling(tmp_path, monkeypatch):
    p = tmp_path / "puzzles.csv"
    p.write_text("PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags\n"
                 "a1,8/8/8/8/8/8/8/K6k w - - 0 1,a1a2 h1h2,1500,80,95,100,fork middlegame,u,\n"
                 "a2,8/8/8/8/8/8/8/K6k w - - 0 1,a1a2 h1h2,2500,80,95,100,fork,u,\n"
                 "a3,8/8/8/8/8/8/8/K6k w - - 0 1,a1a2 h1h2,1450,80,50,100,fork,u,\n")
    got = plan_mod.sample_puzzles(str(p), ["fork"], 1500)
    assert [x["id"] for x in got["fork"]] == ["a1"]
    assert plan_mod.sample_puzzles(str(tmp_path / "missing.csv"), ["fork"], 1500) == {}


# -- API ------------------------------------------------------------------------

def test_api_scoping_and_filters(client, login, db):
    add_game(db, "b1", tc="blitz")
    add_game(db, "r1", tc="rapid")
    login([A])
    r = client.get("/api/stats/overview")
    assert r.status_code == 200
    body = r.get_json()
    assert body["player_id"] == A and body["stale"] is False and body["overview"]["games"] == 2
    assert body["skills"]["areas"][0]["area"] == "opening"
    r = client.get("/api/stats/overview?time_class=rapid").get_json()
    assert r["overview"]["games"] == 1 and r["games_analysed"] == 1
    assert client.get("/api/stats/overview?time_class=nope").status_code == 400
    assert client.get(f"/api/stats/phases?player={B}").status_code == 403
    for path in ("/api/stats/endgames", "/api/stats/time", "/api/stats/tactics", "/api/weaknesses", "/api/plan"):
        assert client.get(path).status_code == 200, path
    o = client.get("/api/stats/openings?color=white&level=variation").get_json()
    assert list(o["openings"]) == ["white"] and o["openings"]["white"]["items"][0]["games"] == 2
    assert client.get("/api/stats/openings?level=bad").status_code == 400


def test_api_requires_login(client):
    assert client.get("/api/stats/overview").status_code == 401


def test_api_staleness(client, login, db, monkeypatch):
    add_game(db, "g1")
    login([A])
    first = client.get("/api/stats/overview").get_json()
    assert first["overview"]["games"] == 1
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=1)
    add_game(db, "g2", analysed_at=later)
    monkeypatch.setattr(stats_api, "SYNC_LIMIT", 1)              # "big" account -> queue, serve stale
    r = client.get("/api/stats/overview").get_json()
    assert r["stale"] is True and r["overview"]["games"] == 1
    assert db.jobs.find_one({"key": f"stats:{A}"})["status"] == "queued"
    monkeypatch.setattr(stats_api, "SYNC_LIMIT", 300)            # small account -> recompute inline
    db.games.update_one({"_id": "chesscom:g2"}, {"$set": {"analysis.analysed_at": T0}})
    db.player_stats.update_one({"_id": A}, {"$set": {"computed_at": T0 - dt.timedelta(1)}})
    r = client.get("/api/stats/overview").get_json()
    assert r["stale"] is False and r["overview"]["games"] == 2


def test_stats_facts_are_cached_and_refreshed(db):
    res = analyse_game(SCHOLARS_MATE, FakeEvaluator())
    gid = "chesscom:sm"
    res["summary"]["analysed_at"] = T0
    db.games.insert_one({"_id": gid, "time_class": "rapid", "time_control": "600", "end_time": T0,
                         "white": {"player_id": A, "rating": 1200}, "black": {"player_id": B, "rating": 1200},
                         "result": {"winner": "white", "termination": "checkmate"},
                         "chesscom_accuracies": None,
                         "analysis_state": {"status": "done"}, "analysis": res["summary"]})
    db.game_moves.insert_one({"_id": gid, "moves": res["moves"]})
    strip = lambda d: {k: v for k, v in d.items() if k != "computed_at"}

    first = compute_player_stats(db, A)
    assert db.game_facts.count_documents({"player_id": A}) == 1

    # Second run must not need game_moves at all, and must produce the same document.
    saved = list(db.game_moves.find())
    db.game_moves.delete_many({})
    assert strip(compute_player_stats(db, A)) == strip(first)

    # Chess.com accuracy added later -> fingerprint changes -> facts rebuilt from game_moves.
    db.game_moves.insert_many(saved)
    db.games.update_one({"_id": gid}, {"$set": {"chesscom_accuracies": {"white": 91.0, "black": 40.0}}})
    again = compute_player_stats(db, A)
    assert again["overview"]["all"]["chesscom_accuracy"]["games"] == 1
