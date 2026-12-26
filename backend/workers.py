"""Worker process: analyses games and runs queued jobs.

    python -m backend.workers            # one worker (one Stockfish process)
    python -m backend.workers --procs 6  # six worker processes

Each loop iteration prefers queued jobs (sync / mining / stats) and otherwise
claims the next game needing engine analysis.
"""
import argparse
import datetime as dt
import importlib
import logging
import multiprocessing as mp
import os
import socket
import time

from . import config, db as dbmod, jobs, pipeline
from .analysis.engine import EngineDied, Evaluator, MongoCache

log = logging.getLogger("worker")

# job type -> "module:function". Each handler is called as handler(db, job, ctx).
HANDLERS = {
    "sync_player": "backend.sync.chesscom:sync_player_job",
    "mine_game": "backend.mining.mine:mine_game_job",
    "stats_player": "backend.stats.compute:stats_player_job",
}


def _resolve(path):
    mod, fn = path.split(":")
    return getattr(importlib.import_module(mod), fn)


class Context:
    """Owns this worker's single Stockfish process, reused across games.

    Created lazily, so sync-only workers never start Stockfish. Replaced with a
    fresh process when it dies (EngineDied) and, as hygiene, every
    ENGINE_RECYCLE_GAMES games.
    """

    def __init__(self, db, factory=None):
        self.db = db
        self._ev = None
        self._factory = factory or (lambda: Evaluator(cache=MongoCache(db)))
        self.games_on_engine = 0
        self.engine_starts = 0

    @property
    def evaluator(self):
        if self._ev is not None and getattr(self._ev, "dead", False):
            log.warning("stockfish died after %d games; starting a new one", self.games_on_engine)
            self.reset_engine()
        if self._ev is None:
            self._ev = self._factory()
            self.engine_starts += 1
        return self._ev

    def reset_engine(self):
        if self._ev is not None:
            self._ev.close()
        self._ev = None
        self.games_on_engine = 0

    def game_done(self):
        self.games_on_engine += 1
        if self.games_on_engine >= config.ENGINE_RECYCLE_GAMES:
            log.info("recycling stockfish after %d games", self.games_on_engine)
            self.reset_engine()

    def close(self):
        self.reset_engine()


STATS_EVERY = 15  # seconds: while games are flowing, refresh dashboards at most this often (recomputes
                  # read only cached per-game facts, so this is cheap; see stats/compute.py)


def _run_job(db, ctx, job):
    try:
        result = _resolve(HANDLERS[job["type"]])(db, job, ctx)
        jobs.complete(db, job, result)
    except EngineDied as e:
        # ctx.evaluator starts a new Stockfish on next use; the job doesn't lose an attempt
        # unless it keeps killing engines.
        if job.get("engine_crashes", 0) + 1 < config.ENGINE_MAX_CRASHES:
            log.warning("engine died during job %s, requeued", job["key"])
            jobs.release(db, job, repr(e)[:500])
        else:
            log.error("job %s killed the engine %d times", job["key"], config.ENGINE_MAX_CRASHES)
            jobs.fail(db, {**job, "attempts": jobs.MAX_ATTEMPTS}, e)
    except Exception as e:
        log.exception("job %s failed", job["key"])
        jobs.fail(db, job, e)
    return True


def run_once(db, ctx, worker_id, job_types=None, analyse=True):
    """Do one unit of work. Returns True if something was done.

    Order keeps users' progress moving: Chess.com sync first (it feeds everything),
    then stats that have waited STATS_EVERY seconds (dashboards fill in while
    analysis runs), then engine analysis, then the rest (fresh stats, puzzle mining).
    """
    allowed = set(job_types or HANDLERS)
    if "sync_player" in allowed and (job := jobs.claim(db, worker_id, ["sync_player"])):
        return _run_job(db, ctx, job)
    if "stats_player" in allowed and (job := jobs.claim(db, worker_id, ["stats_player"],
                                                        created_before=jobs.now() - dt.timedelta(seconds=STATS_EVERY))):
        return _run_job(db, ctx, job)
    if analyse:
        game = pipeline.claim_next_game(db, worker_id)
        if game:
            status = pipeline.analyse_claimed(db, game, ctx.evaluator)
            log.info("analysed %s: %s", game["_id"], status)
            if status != "requeued":
                ctx.game_done()
            return True
    if job := jobs.claim(db, worker_id, list(allowed)):
        return _run_job(db, ctx, job)
    return False


def loop(job_types=None, analyse=True, idle_sleep=2.0):
    db = dbmod.get_db()
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    ctx = Context(db)
    log.info("worker %s started (analyse=%s)", worker_id, analyse)
    try:
        while True:
            if not run_once(db, ctx, worker_id, job_types, analyse):
                time.sleep(idle_sleep)
    finally:
        ctx.close()


def _child(args):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    loop(job_types=args.get("types"), analyse=args.get("analyse", True))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--procs", type=int, default=1)
    p.add_argument("--sync-only", action="store_true",
                   help="only run sync jobs (one in-flight Chess.com request per process)")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    dbmod.ensure_indexes()
    spec = {"types": ["sync_player"], "analyse": False} if a.sync_only else {}
    if a.procs == 1:
        _child(spec)
        return
    procs = [mp.Process(target=_child, args=(spec,)) for _ in range(a.procs)]
    for pr in procs:
        pr.start()
    for pr in procs:
        pr.join()


if __name__ == "__main__":
    main()
