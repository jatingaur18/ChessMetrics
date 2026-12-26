"""Stats endpoints, served from `player_stats` (shapes in `backend/stats/compute.py`).

All accept `?player=&time_class=` (time_class defaults to "all"). Stats that are
missing or older than the newest analysed game are recomputed inline for small
accounts (< SYNC_LIMIT analysed games); bigger ones get a `stats_player` job and
the old document is served with `"stale": true`.
"""
import datetime as dt

from flask import Blueprint, request

from .. import jobs
from ..db import get_db
from ..stats.compute import BUCKETS, STATS_VERSION, compute_player_stats, games_query
from .common import error, login_required, resolve_player

bp = Blueprint("stats", __name__, url_prefix="/api")

SYNC_LIMIT = 300


def _utc(t):
    if isinstance(t, dt.datetime) and t.tzinfo is None:
        return t.replace(tzinfo=dt.timezone.utc)
    return t


def _needs_refresh(db, pid, doc):
    if doc is None or doc.get("stats_version") != STATS_VERSION:
        return True
    newest = db.games.find_one({**games_query(pid), "analysis.analysed_at": {"$ne": None}},
                               {"analysis.analysed_at": 1}, sort=[("analysis.analysed_at", -1)])
    at = _utc(((newest or {}).get("analysis") or {}).get("analysed_at"))
    computed = _utc(doc.get("computed_at"))
    return bool(at and computed and at > computed)


def load_stats(pid):
    """-> (doc or None, stale)."""
    db = get_db()
    doc = db.player_stats.find_one({"_id": pid})
    if not _needs_refresh(db, pid, doc):
        return doc, False
    if db.games.count_documents(games_query(pid)) < SYNC_LIMIT:
        return compute_player_stats(db, pid), False
    jobs.enqueue(db, "stats_player", f"stats:{pid}", {"player_id": pid}, priority=2)
    return doc, True


def _respond(section, shape=None):
    pid = resolve_player()
    tc = request.args.get("time_class") or "all"
    if tc not in BUCKETS:
        return error(400, f"time_class must be one of {', '.join(BUCKETS)}")
    doc, stale = load_stats(pid)
    out = {"player_id": pid, "time_class": tc, "stale": stale,
           "computed_at": doc.get("computed_at") if doc else None,
           "games_analysed": (doc.get("games_by_time_class") or {}).get(tc, 0) if doc else 0}
    data = ((doc or {}).get(section) or {}).get(tc)
    out.update(shape(data, doc, tc) if shape else {section: data})
    return out


@bp.get("/stats/overview")
@login_required
def overview():
    return _respond("overview", lambda d, doc, tc: {
        "overview": d, "skills": ((doc or {}).get("skills") or {}).get(tc)})


@bp.get("/stats/openings")
@login_required
def openings():
    level = request.args.get("level") or "family"
    color = request.args.get("color")
    if level not in ("family", "variation"):
        return error(400, "level must be family or variation")
    if color not in (None, "", "white", "black"):
        return error(400, "color must be white or black")
    colors = [color] if color else ["white", "black"]

    def shape(d, doc, tc):
        d = d or {}
        return {"level": level, "color": color or None,
                "openings": {c: {"games": (d.get(c) or {}).get("games", 0),
                                 "items": (d.get(c) or {}).get(level, [])} for c in colors}}
    return _respond("openings", shape)


@bp.get("/stats/phases")
@login_required
def phases():
    return _respond("phases")


@bp.get("/stats/endgames")
@login_required
def endgames():
    return _respond("endgames")


@bp.get("/stats/time")
@login_required
def time_stats():
    return _respond("time")


@bp.get("/stats/tactics")
@login_required
def tactics():
    return _respond("tactics")


@bp.get("/weaknesses")
@login_required
def weaknesses():
    return _respond("weaknesses", lambda d, doc, tc: {"weaknesses": d or []})


@bp.get("/plan")
@login_required
def plan():
    return _respond("plan")
