"""MongoDB access. See PLAN.md §9 for the data model.

Shared layer (keyed by game / chess account, never by app user):
  players, games, game_moves, evals, mistakes, sync_state
Personal layer (keyed by app user): users, srs_cards, review_log
Derived: player_stats
Infrastructure: jobs, verifications
"""
from pymongo import ASCENDING, DESCENDING, MongoClient

from . import config

_client = None
_db = None


def get_db():
    from flask import g, has_request_context
    if has_request_context() and "career_db" in g:
        return g.career_db
    global _client, _db
    if _db is None:
        _client = MongoClient(config.MONGO_URL, tz_aware=True)
        _db = _client[config.MONGO_DB]
    return _db


def set_db(db):
    """Inject a database (tests use mongomock)."""
    global _db
    _db = db


def ensure_indexes(db=None):
    if db is None:   # pymongo Database objects refuse bool(); mongomock doesn't, so tests can't catch this
        db = get_db()
    db.players.create_index([("platform", ASCENDING), ("username_lower", ASCENDING)], unique=True)
    db.users.create_index("linked_players", unique=True, sparse=True)
    db.games.create_index([("white.player_id", ASCENDING), ("end_time", DESCENDING)])
    db.games.create_index([("black.player_id", ASCENDING), ("end_time", DESCENDING)])
    # Analysis queue (pipeline.claimable_filter / QUEUE_SORT): one index per $or branch.
    queue_order = [("analysis_priority", DESCENDING), ("analysis_rank", ASCENDING), ("end_time", DESCENDING)]
    db.games.create_index([("analysis_state.status", ASCENDING)] + queue_order, name="queue_by_status")
    db.games.create_index([("analysis_state.stale", ASCENDING)] + queue_order, name="queue_stale", sparse=True)
    try:   # superseded by queue_by_status
        db.games.drop_index("analysis_state.status_1_analysis_priority_-1_end_time_-1")
    except Exception:
        pass
    db.evals.create_index([("epd", ASCENDING), ("engine_id", ASCENDING),
                           ("nodes", ASCENDING), ("multipv", ASCENDING)], unique=True)
    db.mistakes.create_index([("player_id", ASCENDING), ("kind", ASCENDING)])
    db.mistakes.create_index([("player_id", ASCENDING), ("motifs", ASCENDING)])
    db.srs_cards.create_index([("user_id", ASCENDING), ("mistake_id", ASCENDING)], unique=True)
    db.srs_cards.create_index([("user_id", ASCENDING), ("due", ASCENDING)])
    db.review_log.create_index([("user_id", ASCENDING), ("reviewed_at", DESCENDING)])
    db.jobs.create_index("key", unique=True)
    db.jobs.create_index([("status", ASCENDING), ("priority", DESCENDING), ("created_at", ASCENDING)])
    db.verifications.create_index("expires_at", expireAfterSeconds=0)
    db.game_facts.create_index("player_id")

    from .pipeline import migrate_queue
    migrate_queue(db)
