"""Tiny MongoDB-backed job queue (sync, mining, stats).

Engine analysis does NOT go through this queue: workers claim games directly
from `games` (pipeline.claim_next_game), which is what guarantees a game is
analysed once even when two users' syncs race (PLAN.md §9.3).

Jobs are deduplicated by `key`: enqueueing a key that is already queued or
running is a no-op, so e.g. many "recompute stats for P" requests collapse
into one.
"""
import datetime as dt
import traceback

from pymongo import ReturnDocument

LEASE = dt.timedelta(minutes=15)
MAX_ATTEMPTS = 3


def now():
    return dt.datetime.now(dt.timezone.utc)


def enqueue(db, type_, key, payload=None, priority=0, rerun=True):
    """Queue a job. If `key` is done/failed and rerun=True, it is queued again."""
    t = now()
    existing = db.jobs.find_one({"key": key})
    if existing is None:
        try:
            db.jobs.insert_one({"key": key, "type": type_, "payload": payload or {}, "priority": priority,
                                "status": "queued", "attempts": 0, "created_at": t, "run_after": t,
                                "progress": None, "error": None})
        except Exception:  # lost a race with another enqueue of the same key
            pass
        return
    if existing["status"] in ("queued", "running"):
        if priority > existing.get("priority", 0):
            db.jobs.update_one({"_id": existing["_id"]}, {"$set": {"priority": priority}})
        return
    if rerun:
        db.jobs.update_one({"_id": existing["_id"], "status": existing["status"]},
                           {"$set": {"status": "queued", "payload": payload or {}, "priority": priority,
                                     "attempts": 0, "run_after": t, "error": None, "created_at": t}})


def claim(db, worker_id, types=None, created_before=None):
    """Take the best claimable job (optionally only types / only jobs queued before a time)."""
    t = now()
    claimable = {"$or": [{"status": "queued", "run_after": {"$lte": t}},
                         {"status": "running", "lease_until": {"$lt": t}}]}
    parts = [claimable]
    if types:
        parts.append({"type": {"$in": list(types)}})
    if created_before is not None:
        parts.append({"created_at": {"$lte": created_before}})
    q = {"$and": parts} if len(parts) > 1 else claimable
    return db.jobs.find_one_and_update(
        q, {"$set": {"status": "running", "worker": worker_id, "lease_until": t + LEASE, "started_at": t}},
        sort=[("priority", -1), ("created_at", 1)], return_document=ReturnDocument.AFTER)


def heartbeat(db, job, progress=None):
    upd = {"lease_until": now() + LEASE}
    if progress is not None:
        upd["progress"] = progress
    db.jobs.update_one({"_id": job["_id"], "worker": job["worker"]}, {"$set": upd})


def complete(db, job, result=None):
    db.jobs.update_one({"_id": job["_id"], "worker": job["worker"]},
                       {"$set": {"status": "done", "finished_at": now(), "result": result}})


def fail(db, job, exc):
    attempts = job.get("attempts", 0) + 1
    status = "failed" if attempts >= MAX_ATTEMPTS else "queued"
    db.jobs.update_one({"_id": job["_id"], "worker": job["worker"]},
                       {"$set": {"status": status, "attempts": attempts,
                                 "run_after": now() + dt.timedelta(seconds=30 * 2 ** attempts),
                                 "error": "".join(traceback.format_exception_only(type(exc), exc)).strip()}})


def release(db, job, reason=None):
    """Put a running job back in the queue now, without counting an attempt
    (the worker, not the job, failed, e.g. its Stockfish crashed). Returns the crash count."""
    crashes = job.get("engine_crashes", 0) + 1
    db.jobs.update_one({"_id": job["_id"], "worker": job["worker"]},
                       {"$set": {"status": "queued", "run_after": now(), "engine_crashes": crashes,
                                 "error": reason}})
    return crashes


def get(db, key):
    return db.jobs.find_one({"key": key}, {"_id": 0})
