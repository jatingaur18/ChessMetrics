"""Engine-analysis pipeline over the shared `games` collection (PLAN.md §9.3-9.4).

A game is analysed once, for both colours. Workers claim games atomically, so
concurrent syncs of two users who played each other can't double-analyse.
"""
import datetime as dt
import logging

from pymongo import ReturnDocument

from . import config, jobs
from .analysis.engine import EngineDied
from .analysis.game import SkipGame, analyse_game

log = logging.getLogger(__name__)
LEASE = dt.timedelta(minutes=10)

# Queue order. analysis_rank = the game's position (0 = newest) in the history of the
# player whose sync imported it ($min over both players). Sorting by rank before date
# round-robins between users: everyone's newest game, then everyone's 2nd newest, ...
# so 500 simultaneous sign-ups each see results quickly instead of queueing behind
# each other's 100 recent games.
QUEUE_SORT = [("analysis_priority", -1), ("analysis_rank", 1), ("end_time", -1)]
LEGACY_RANK = 10 ** 6   # games imported before ranks existed go after ranked ones


def _now():
    return dt.datetime.now(dt.timezone.utc)


def new_game_fields(rules="chess"):
    """Fields a freshly imported game needs to be picked up by claim_next_game."""
    return {"analysis_state": {"status": "pending"}} if rules == "chess" else {}


def claimable_filter(t=None):
    """Every branch is an equality on an indexed field, so each is served by an index in
    QUEUE_SORT order (no collection scan, no in-memory sort). Never add a branch like
    {"analysis_state": {"$exists": False}}: one unindexable $or branch makes MongoDB
    scan the whole collection on every claim.

    Version bumps don't need a branch here: migrate_queue() flags stale games once.
    """
    t = t or _now()
    return {"$or": [
        {"analysis_state.status": "pending"},
        {"analysis_state.stale": True},
        {"analysis_state.status": "failed", "analysis_state.attempts": {"$lt": 3},
         "analysis_state.retry_after": {"$lte": t}},
        {"analysis_state.status": "running", "analysis_state.lease_until": {"$lt": t}},
    ], "rules": "chess"}


def _claim_update(worker_id, t):
    return {"$set": {"analysis_state.status": "running", "analysis_state.worker": worker_id,
                     "analysis_state.lease_until": t + LEASE, "analysis_state.started_at": t},
            "$unset": {"analysis_state.stale": ""}}


def claim_next_game(db, worker_id):
    """Atomically take the highest-priority game that needs analysis, or None."""
    t = _now()
    return db.games.find_one_and_update(claimable_filter(t), _claim_update(worker_id, t),
                                        sort=QUEUE_SORT, return_document=ReturnDocument.AFTER)


def claim_game(db, game_id, worker_id):
    """Claim one specific game (used by tests and on-demand re-analysis)."""
    t = _now()
    q = claimable_filter(t)
    q["_id"] = game_id
    return db.games.find_one_and_update(q, _claim_update(worker_id, t), return_document=ReturnDocument.AFTER)


def migrate_queue(db):
    """One-off data fixes, recorded in `meta` so they run once, not on every start.

    1. Games without analysis_state (imported by older code) become "pending";
       games without analysis_rank get LEGACY_RANK.
    2. After an ANALYSIS_VERSION bump, done/skipped games at an older version are
       flagged stale (they stay "done", so dashboards keep working until re-analysed).
    """
    meta = db.meta.find_one({"_id": "queue"}) or {}
    upd = {}
    if not meta.get("legacy_migrated"):
        db.games.update_many({"analysis_state": {"$exists": False}, "rules": "chess"},
                             {"$set": {"analysis_state": {"status": "pending"}}})
        db.games.update_many({"analysis_rank": {"$exists": False}}, {"$set": {"analysis_rank": LEGACY_RANK}})
        upd["legacy_migrated"] = True
    v = config.ANALYSIS_VERSION
    if meta.get("stale_flagged_for", 0) < v:
        n = db.games.update_many({"analysis_state.status": {"$in": ["done", "skipped"]},
                                  "analysis_state.version": {"$lt": v}},
                                 {"$set": {"analysis_state.stale": True}}).modified_count
        if n:
            log.info("flagged %d games for re-analysis at version %d", n, v)
        upd["stale_flagged_for"] = v
    if upd:
        db.meta.update_one({"_id": "queue"}, {"$set": upd}, upsert=True)


def is_registered(db, player_id):
    return bool(player_id) and db.users.find_one({"linked_players": player_id}, {"_id": 1}) is not None


def registered_colors(db, game):
    """Colours whose chess account is linked to an app user (only these get puzzle mining and stats)."""
    return [c for c in ("white", "black") if is_registered(db, game.get(c, {}).get("player_id"))]


def analyse_claimed(db, game, evaluator):
    """Run analysis for a claimed game and persist results. Returns the final status."""
    gid, worker = game["_id"], game["analysis_state"]["worker"]
    mine = {"_id": gid, "analysis_state.worker": worker, "analysis_state.status": "running"}
    prev_version = game.get("analysis", {}).get("version", 0) if game.get("analysis") else 0
    try:
        result = analyse_game(game["pgn"], evaluator, game_key=gid)
    except SkipGame as e:
        db.games.update_one(mine, {"$set": {"analysis_state": {
            "status": "skipped", "version": config.ANALYSIS_VERSION, "reason": str(e), "at": _now()}}})
        return "skipped"
    except EngineDied as e:
        # Infrastructure failure: the worker restarts Stockfish (workers.Context) and the
        # game goes straight back to the queue without spending one of its 3 attempts,
        # unless it keeps killing engines, in which case it's failed like any other error.
        crashes = game.get("analysis_state", {}).get("engine_crashes", 0) + 1
        if crashes < config.ENGINE_MAX_CRASHES:
            log.warning("engine died on %s (%d/%d), requeued", gid, crashes, config.ENGINE_MAX_CRASHES)
            db.games.update_one(mine, {"$set": {"analysis_state": {
                "status": "pending", "version": prev_version, "engine_crashes": crashes}}})
            return "requeued"
        log.error("game %s killed the engine %d times", gid, crashes)
        attempts = game.get("analysis_state", {}).get("attempts", 0) + 1
        db.games.update_one(mine, {"$set": {"analysis_state": {
            "status": "failed", "version": prev_version, "attempts": max(attempts, 3), "error": repr(e)[:500],
            "engine_crashes": crashes, "retry_after": _now()}}})
        return "failed"
    except Exception as e:  # bug / bad data -> retry later, version not advanced
        log.exception("analysis failed for %s", gid)
        attempts = game.get("analysis_state", {}).get("attempts", 0) + 1
        db.games.update_one(mine, {"$set": {"analysis_state": {
            "status": "failed", "version": prev_version, "attempts": attempts, "error": repr(e)[:500],
            "retry_after": _now() + dt.timedelta(minutes=5 * attempts)}}})
        return "failed"

    summary = result["summary"]
    summary["analysed_at"] = _now()
    db.game_moves.replace_one({"_id": gid}, {"_id": gid, "version": config.ANALYSIS_VERSION,
                                             "moves": result["moves"]}, upsert=True)
    res = db.games.update_one(mine, {"$set": {
        "analysis": summary,
        "analysis_state": {"status": "done", "version": config.ANALYSIS_VERSION, "at": _now()}}})
    if res.matched_count == 0:   # lease lost to another worker; their result wins
        return "lost"
    after_analysis(db, db.games.find_one({"_id": gid}))
    return "done"


def after_analysis(db, game):
    """Follow-up work for registered colours only: stats refresh and puzzle mining.

    Opponents who aren't users get no stats job (most games have one); if someone
    opens such a player's stats, api/stats.py computes them on demand.
    """
    for color in registered_colors(db, game):
        pid = game[color]["player_id"]
        jobs.enqueue(db, "stats_player", f"stats:{pid}", {"player_id": pid}, priority=1)
        if not game.get("analysis", {}).get("mined", {}).get(color):
            jobs.enqueue(db, "mine_game", f"mine:{game['_id']}:{color}",
                         {"game_id": game["_id"], "color": color}, priority=0, rerun=False)


def enqueue_unmined_for_player(db, player_id):
    """When a player becomes a registered user, mine their side of games that already exist
    and build their stats (no stats job ran for them while they were only an opponent)."""
    jobs.enqueue(db, "stats_player", f"stats:{player_id}", {"player_id": player_id}, priority=1)
    for color in ("white", "black"):
        for g in db.games.find({f"{color}.player_id": player_id, "analysis_state.status": "done",
                                f"analysis.mined.{color}": {"$ne": True}}, {"_id": 1}):
            jobs.enqueue(db, "mine_game", f"mine:{g['_id']}:{color}",
                         {"game_id": g["_id"], "color": color}, priority=0, rerun=False)
