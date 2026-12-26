"""FSRS scheduling over `srs_cards` (PLAN.md §6.3), via py-fsrs.

Cards are personal and created lazily: a mistake becomes a card for a user the
first time it is served. Eligible mistakes belong to one of the user's linked
players and come from games that ended at least 24 h ago.
"""
import datetime as dt
import statistics

from fsrs import Card, Rating, Scheduler, State

DEFAULT_DAILY_NEW = 15
RECENT_GAME_HOLD = dt.timedelta(hours=24)
EASY_FRACTION = 0.3       # solved in < 30% of the user's median solve time -> Easy
MIN_MEDIAN_SAMPLES = 5
RECENCY_HALF_LIFE_DAYS = 60
NEW_CANDIDATES = 300

scheduler = Scheduler(desired_retention=0.9)


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def _aware(t):
    return t.replace(tzinfo=dt.timezone.utc) if t is not None and t.tzinfo is None else t


def day_start(t):
    return t.replace(hour=0, minute=0, second=0, microsecond=0)


def rating_for(correct, hint_used=False, wrong_first=False, ms=None, median_ms=None):
    """Outcome -> FSRS rating. Revealing the solution counts as not correct."""
    if not correct:
        return Rating.Again
    if hint_used or wrong_first:
        return Rating.Hard
    if ms is not None and median_ms and ms < EASY_FRACTION * median_ms:
        return Rating.Easy
    return Rating.Good


def median_solve_ms(db, user_id, sample=100):
    """Median time of the user's recent correct solves, or None with too little history."""
    times = [r["ms"] for r in db.review_log.find(
        {"user_id": user_id, "correct": True, "ms": {"$gt": 0}}, {"ms": 1}).sort("reviewed_at", -1).limit(sample)]
    return statistics.median(times) if len(times) >= MIN_MEDIAN_SAMPLES else None


def eligible_filter(user, t):
    return {"player_id": {"$in": user.get("linked_players", [])},
            "end_time": {"$lte": t - RECENT_GAME_HOLD},
            "exercise.mode": {"$in": ["unique", "retry"]}}


def ensure_card(db, user, mistake, t=None):
    """The user's card for `mistake`, created on first use."""
    t = t or now_utc()
    card = Card(due=t)
    db.srs_cards.update_one(
        {"user_id": user["_id"], "mistake_id": mistake["_id"]},
        {"$setOnInsert": {"player_id": mistake["player_id"], "fsrs": card.to_dict(), "due": t,
                          "state": int(card.state), "reps": 0, "lapses": 0, "suspended": False,
                          "created_at": t}},
        upsert=True)
    return db.srs_cards.find_one({"user_id": user["_id"], "mistake_id": mistake["_id"]})


def review(db, card_doc, rating, t=None):
    """Apply one review to a card doc; returns the updated doc."""
    t = t or now_utc()
    card = Card.from_dict(card_doc["fsrs"])
    lapse = rating == Rating.Again and card.state == State.Review
    card, _ = scheduler.review_card(card, rating, t)
    upd = {"fsrs": card.to_dict(), "due": card.due, "state": int(card.state), "last_review": t}
    db.srs_cards.update_one({"_id": card_doc["_id"]},
                            {"$set": upd, "$inc": {"reps": 1, "lapses": int(lapse)}})
    return db.srs_cards.find_one({"_id": card_doc["_id"]})


def new_today(db, user_id, t):
    return db.srs_cards.count_documents({"user_id": user_id, "created_at": {"$gte": day_start(t)}})


def daily_new_limit(user):
    return int((user.get("settings") or {}).get("daily_new_cards", DEFAULT_DAILY_NEW))


def _priority(m, t):
    """Bigger loss first; recent games weigh more (half-life RECENCY_HALF_LIFE_DAYS)."""
    end = _aware(m.get("end_time"))
    age = (t - end).total_seconds() / 86400 if end else 365
    return m.get("loss", 0) * 0.5 ** (max(0, age) / RECENCY_HALF_LIFE_DAYS)


def _new_candidates(db, user, t, limit, filters=None):
    existing = db.srs_cards.distinct("mistake_id", {"user_id": user["_id"]})
    q = {"$and": [eligible_filter(user, t), filters or {}, {"_id": {"$nin": existing}}]}
    pool = list(db.mistakes.find(q).sort("end_time", -1).limit(max(NEW_CANDIDATES, limit)))
    pool.sort(key=lambda m: -_priority(m, t))
    return pool[:limit]


def next_cards(db, user, limit=10, t=None, filters=None):
    """[(card_doc, mistake, is_new)]: due cards first (oldest due first), then new ones.

    `filters` is a mistakes query fragment (e.g. {"motifs": "fork"}) narrowing both sets;
    the study plan links to filtered sessions (see mistake_filters).
    """
    t = t or now_utc()
    out = []
    due = list(db.srs_cards.find({"user_id": user["_id"], "suspended": {"$ne": True}, "due": {"$lte": t},
                                  "player_id": {"$in": user.get("linked_players", [])}})
               .sort("due", 1).limit(limit * (5 if filters else 1)))
    mq = {"$and": [{"_id": {"$in": [c["mistake_id"] for c in due]}}, filters or {}]}
    mistakes = {m["_id"]: m for m in db.mistakes.find(mq)}
    for c in due:
        if c["mistake_id"] in mistakes and len(out) < limit:
            out.append((c, mistakes[c["mistake_id"]], c.get("reps", 0) == 0))
    room = min(limit - len(out), daily_new_limit(user) - new_today(db, user["_id"], t))
    if room > 0:
        for m in _new_candidates(db, user, t, room, filters):
            out.append((ensure_card(db, user, m, t), m, True))
    return out


FILTER_FIELDS = {"motif": "motifs", "kind": "kind", "phase": "phase",
                 "opening": "opening_family", "color": "color"}


def mistake_filters(args):
    """Query-string args (motif, kind, phase, opening, color) -> mistakes query fragment.

    Only ever combined with $and, so a filter can narrow but never widen whose mistakes are served.
    """
    return {field: args[arg] for arg, field in FILTER_FIELDS.items() if args.get(arg)}


def deck_stats(db, user, t=None):
    t = t or now_utc()
    uid = user["_id"]
    due_now = db.srs_cards.count_documents({"user_id": uid, "suspended": {"$ne": True}, "due": {"$lte": t},
                                            "player_id": {"$in": user.get("linked_players", [])}})
    q = eligible_filter(user, t)
    q["_id"] = {"$nin": db.srs_cards.distinct("mistake_id", {"user_id": uid})}
    unseen = db.mistakes.count_documents(q)
    new_available = max(0, min(unseen, daily_new_limit(user) - new_today(db, uid, t)))
    reviewed_today = db.review_log.count_documents({"user_id": uid, "reviewed_at": {"$gte": day_start(t)}})

    recent = list(db.review_log.find({"user_id": uid, "reviewed_at": {"$gte": t - dt.timedelta(days=365)}},
                                     {"reviewed_at": 1, "correct": 1}))
    days = {_aware(r["reviewed_at"]).date() for r in recent}
    streak, d = 0, t.date()
    if d not in days:
        d -= dt.timedelta(days=1)    # today's streak isn't broken until the day ends
    while d in days:
        streak += 1
        d -= dt.timedelta(days=1)
    month = [r for r in recent if _aware(r["reviewed_at"]) >= t - dt.timedelta(days=30)]
    retention = round(sum(1 for r in month if r.get("correct")) / len(month), 3) if month else None
    return {"due_now": due_now, "new_available": new_available, "reviewed_today": reviewed_today,
            "streak_days": streak, "retention": retention}
