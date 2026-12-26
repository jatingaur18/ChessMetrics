"""Sync and games endpoints (CONTRACTS.md "Sync and games").

"My games" is a query over the shared `games` collection, never a list on the
user: white.player_id = P or black.player_id = P, with P one of the user's
linked accounts. Colour, result, opponent and accuracy are relative to P.
"""
import datetime as dt
import re

from flask import Blueprint, request

from .. import config, jobs
from ..sync import chesscom
from ..db import get_db
from .common import current_user, error, login_required, page_args, resolve_player

bp = Blueprint("games", __name__)

SECONDS_PER_GAME = 20               # rough engine time per game on one worker
ACTIVE_WORKER_WINDOW = dt.timedelta(minutes=5)
_ECO_RE = re.compile(r'\[ECO "([^"]+)"\]')


def _now():
    return dt.datetime.now(dt.timezone.utc)


# ---------------------------------------------------------------- sync

@bp.post("/api/sync")
@login_required
def sync():
    """Queue a sync of every linked Chess.com account.

    Optional body {max_games}: the user's "analyse my last N games" choice. It is
    saved on the player and used by this and every later sync. Raising it imports
    (and analyses) the older games; lowering it only stops further imports, games
    already imported stay.
    """
    try:
        max_games = chesscom.parse_history_choice((request.get_json(silent=True) or {}).get("max_games"))
    except ValueError as e:
        return error(400, str(e))
    db, queued = get_db(), []
    for pid in current_user().get("linked_players", []):
        if not pid.startswith("chesscom:"):
            continue
        if max_games:
            chesscom.set_history_choice(db, pid, max_games)
        jobs.enqueue(db, "sync_player", f"sync:{pid}", {"player_id": pid}, priority=3)
        db.players.update_one({"_id": pid, "sync.status": {"$ne": "running"}}, {"$set": {"sync.status": "queued"}})
        queued.append(pid)
    return {"queued": queued}


def _pending_query(pid):
    """Chess games of `pid` that still need (or are getting) engine analysis at the current version."""
    return {"$and": [
        {"$or": [{"white.player_id": pid}, {"black.player_id": pid}]},
        {"rules": "chess"},
        {"$nor": [
            {"analysis_state.status": {"$in": ["done", "skipped"]},
             "analysis_state.version": {"$gte": config.ANALYSIS_VERSION}},
            {"analysis_state.status": "failed", "analysis_state.attempts": {"$gte": 3}},
        ]},
    ]}


def _active_workers(db):
    """Workers seen in the last 5 minutes: those holding a running game or a recently started job."""
    since = _now() - ACTIVE_WORKER_WINDOW
    w = set(db.games.distinct("analysis_state.worker",
                              {"analysis_state.status": "running", "analysis_state.started_at": {"$gte": since}}))
    w |= set(db.jobs.distinct("worker", {"started_at": {"$gte": since}}))
    return len({x for x in w if x})


RATE_WINDOW = dt.timedelta(minutes=15)
STALL_AFTER = dt.timedelta(minutes=2)


def _ago(t):
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return _now() - t


@bp.get("/api/sync/status")
@login_required
def sync_status():
    """Per linked player: where the import -> analysis -> puzzles/stats pipeline is.

    stage: "importing" (Chess.com sync queued/running) | "analysing" (games waiting for
    the engine) | "finishing" (puzzle mining / stats jobs pending) | "error" | "done".
    eta_seconds uses the player's measured analysis rate over the last 15 min when there
    is one, else pending x 20 s / active workers. worker_missing is true when work is
    waiting but no worker has picked anything up for 2 minutes (no worker process running).
    """
    db = get_db()
    n_workers = _active_workers(db)
    out = []
    for pid in current_user().get("linked_players", []):
        p = db.players.find_one({"_id": pid}) or {}
        s = p.get("sync") or {}
        job = jobs.get(db, f"sync:{pid}")
        importing = bool(job and job["status"] in ("queued", "running"))
        status = job["status"] if importing else s.get("status", "idle")
        mine = {"$or": [{"white.player_id": pid}, {"black.player_id": pid}]}
        chess_games = {**mine, "rules": "chess"}
        imported = db.games.count_documents(chess_games)
        analysed = db.games.count_documents({**chess_games, "analysis_state.status": "done"})
        skipped = db.games.count_documents({**chess_games, "analysis_state.status": "skipped"})
        failed = db.games.count_documents({**chess_games, "analysis_state.status": "failed"})
        pending = db.games.count_documents(_pending_query(pid))
        running = list(db.games.find({**mine, "analysis_state.status": "running"},
                                     {"pgn": 0}).limit(3))
        recent = list(db.games.find({**chess_games, "analysis_state.status": "done"}, {"pgn": 0})
                      .sort("analysis_state.at", -1).limit(5))
        # Measured rate: games finished in the last 15 min over the span they actually cover
        # (at least 1 min), so the first few results already give a sensible ETA.
        since = _now() - RATE_WINDOW
        finished = [g["analysis_state"]["at"] for g in db.games.find(
            {**chess_games, "analysis_state.status": "done", "analysis_state.at": {"$gte": since}},
            {"analysis_state.at": 1})]
        done_recently = len(finished)
        span_min = max(1.0, _ago(min(finished)).total_seconds() / 60) if finished else None
        rate_per_min = round(done_recently / span_min, 2) if finished else None
        if rate_per_min:
            eta = round(pending / rate_per_min * 60)
        else:
            eta = round(pending * SECONDS_PER_GAME / max(1, n_workers)) if pending else 0
        background = {
            "mining": db.jobs.count_documents({"type": "mine_game", "status": {"$in": ["queued", "running"]},
                                               **_mine_jobs_for(db, pid)}),
            "stats": db.jobs.count_documents({"key": f"stats:{pid}", "status": {"$in": ["queued", "running"]}}),
        }
        sync_job_waiting = bool(job and job["status"] == "queued" and (_ago(job.get("created_at")) or dt.timedelta()) > STALL_AFTER)
        worker_missing = n_workers == 0 and (
            sync_job_waiting or (pending > 0 and not running and not done_recently))
        if s.get("last_error") and not importing:
            stage = "error"
        elif importing:
            stage = "importing"
        elif pending:
            stage = "analysing"
        elif background["mining"] or background["stats"]:
            stage = "finishing"
        else:
            stage = "done"
        out.append({
            "player_id": pid, "status": status, "stage": stage,
            "games_total": max(imported, s.get("games_total") or 0) if importing else imported,
            "imported": imported, "analysed": analysed, "skipped": skipped, "failed": failed,
            "pending": pending, "eta_seconds": eta, "rate_per_min": rate_per_min,
            "max_games": s.get("max_games") or config.HISTORY_MAX_GAMES, "max_games_chosen": bool(s.get("max_games")),
            "import_progress": (job or {}).get("progress") if importing else None,
            "current": [game_item(g, pid) for g in running],
            "recent": [{**game_item(g, pid), "analysed_at": (g.get("analysis_state") or {}).get("at")}
                       for g in recent],
            "background": background,
            "workers_active": n_workers, "worker_missing": worker_missing,
            "last_synced_at": s.get("last_synced_at"), "last_error": s.get("last_error")})
    return {"players": out}


def _mine_jobs_for(db, pid):
    """Restrict mine_game jobs to this player's games (job key is mine:<game_id>:<color>)."""
    ids = [g["_id"] for g in db.games.find({"$or": [{"white.player_id": pid}, {"black.player_id": pid}]},
                                          {"_id": 1}).sort("end_time", -1).limit(5000)]
    return {"payload.game_id": {"$in": ids}}


# ---------------------------------------------------------------- games

def _opening(g):
    op = (g.get("analysis") or {}).get("opening")
    if op:
        return {"name": op.get("name"), "family": op.get("family"), "eco": op.get("eco")}
    m = _ECO_RE.search(g.get("pgn") or "")
    slug = (g.get("eco_url") or "").rstrip("/").rsplit("/", 1)[-1]
    name = slug.replace("-", " ") if slug else None
    return {"name": name, "family": None, "eco": m.group(1) if m else None}


def _accuracy(g, color):
    a = ((g.get("analysis") or {}).get("accuracy") or {}).get(color)
    if a is None:
        a = (g.get("chesscom_accuracies") or {}).get(color)
    return a


def game_item(g, pid):
    color = "white" if (g.get("white") or {}).get("player_id") == pid else "black"
    opp = "black" if color == "white" else "white"
    me, them = g.get(color) or {}, g.get(opp) or {}
    winner = (g.get("result") or {}).get("winner")
    return {
        "id": g["_id"], "url": g.get("url"), "end_time": g.get("end_time"),
        "time_class": g.get("time_class"), "time_control": g.get("time_control"), "rules": g.get("rules"),
        "color": color, "opponent": {"username": them.get("username"), "rating": them.get("rating")},
        "rating": me.get("rating"),
        "result": "draw" if winner is None else "win" if winner == color else "loss",
        "termination": (g.get("result") or {}).get("termination"),
        "accuracy": _accuracy(g, color), "opponent_accuracy": _accuracy(g, opp),
        "opening": _opening(g), "analysed": (g.get("analysis_state") or {}).get("status") == "done",
    }


def _games_query(pid):
    a = request.args
    colors = [a["color"]] if a.get("color") in ("white", "black") else ["white", "black"]
    res = a.get("result")
    clauses = []
    for c in colors:
        cl = {f"{c}.player_id": pid}
        other = "black" if c == "white" else "white"
        if res == "win":
            cl["result.winner"] = c
        elif res == "loss":
            cl["result.winner"] = other
        elif res == "draw":
            cl["result.winner"] = None
        clauses.append(cl)
    conds = [{"$or": clauses}]
    if a.get("time_class"):
        conds.append({"time_class": a["time_class"]})
    if a.get("opening"):
        o = a["opening"]
        conds.append({"$or": [{"analysis.opening.family": o}, {"analysis.opening.name": o},
                              {"analysis.opening.eco": o}]})
    return conds[0] if len(conds) == 1 else {"$and": conds}


@bp.get("/api/games")
@login_required
def games():
    pid = resolve_player()
    page, size = page_args()
    db, q = get_db(), _games_query(pid)
    total = db.games.count_documents(q)
    cur = db.games.find(q, {"tcn": 0}).sort("end_time", -1).skip((page - 1) * size).limit(size)
    return {"items": [game_item(g, pid) for g in cur], "total": total, "page": page, "page_size": size}


@bp.get("/api/games/<path:game_id>")
@login_required
def game_detail(game_id):
    db, user = get_db(), current_user()
    g = db.games.find_one({"_id": game_id})
    if g is None:
        return error(404, "game not found")
    linked = user.get("linked_players", [])
    sides = [(g.get(c) or {}).get("player_id") for c in ("white", "black")]
    want = request.args.get("player")
    if want:
        if want not in linked or want not in sides:
            return error(403, "not your game")
        pid = want
    else:
        mine = [p for p in sides if p in linked]
        if not mine:
            return error(403, "not your game")
        pid = user.get("primary_player") if user.get("primary_player") in mine else mine[0]
    gm = db.game_moves.find_one({"_id": game_id})
    item = game_item(g, pid)
    item.update(white=g.get("white"), black=g.get("black"), pgn=g.get("pgn"),
                chesscom_accuracies=g.get("chesscom_accuracies"))
    return {"game": item, "analysis": g.get("analysis"), "moves": gm["moves"] if gm else None}
