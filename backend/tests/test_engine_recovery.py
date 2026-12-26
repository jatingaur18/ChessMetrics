"""A crashed Stockfish is replaced and the work retried without burning attempts."""
import time

import mongomock
import pytest

from backend import config, jobs, pipeline, workers
from backend.analysis.engine import EngineDied
from backend.db import ensure_indexes
from backend.tests.fakes import SCHOLARS_MATE, FakeEvaluator


@pytest.fixture
def db():
    d = mongomock.MongoClient(tz_aware=True).db
    ensure_indexes(d)
    d.users.drop_indexes()
    return d


def add_game(db, gid="chesscom:g1"):
    db.games.insert_one({"_id": gid, "pgn": SCHOLARS_MATE, "rules": "chess", "end_time": 1,
                         "analysis_priority": 1, "analysis_rank": 0, "analysis_state": {"status": "pending"},
                         "white": {"player_id": "chesscom:A"}, "black": {"player_id": "chesscom:B"}})


class DyingEvaluator(FakeEvaluator):
    """Behaves like Evaluator after its process died: raises and sets .dead."""

    def __init__(self, die_after=0):
        super().__init__()
        self.dead = False
        self.die_after = die_after
        self.closed = False

    def evaluate(self, *a, **k):
        if self.dead or self.positions_searched >= self.die_after:
            self.dead = True
            raise EngineDied("stockfish died: EngineTerminatedError()")
        return super().evaluate(*a, **k)

    def close(self):
        self.closed = True


def test_engine_death_requeues_game_without_attempt(db):
    add_game(db)
    g = pipeline.claim_next_game(db, "w1")
    assert pipeline.analyse_claimed(db, g, DyingEvaluator(die_after=3)) == "requeued"
    st = db.games.find_one()["analysis_state"]
    assert st["status"] == "pending" and st["engine_crashes"] == 1 and "attempts" not in st
    # a healthy engine then finishes it
    g = pipeline.claim_next_game(db, "w1")
    assert pipeline.analyse_claimed(db, g, FakeEvaluator()) == "done"


def test_game_that_keeps_killing_engines_is_failed(db):
    add_game(db)
    statuses = []
    for _ in range(config.ENGINE_MAX_CRASHES):
        g = pipeline.claim_next_game(db, "w1")
        statuses.append(pipeline.analyse_claimed(db, g, DyingEvaluator()))
    assert statuses == ["requeued"] * (config.ENGINE_MAX_CRASHES - 1) + ["failed"]
    assert db.games.find_one()["analysis_state"]["status"] == "failed"
    assert pipeline.claim_next_game(db, "w1") is None      # poison pill: not retried forever


def test_worker_replaces_dead_engine(db):
    made = []

    def factory():
        ev = DyingEvaluator(die_after=3) if not made else FakeEvaluator()
        made.append(ev)
        return ev

    ctx = workers.Context(db, factory=factory)
    add_game(db, "chesscom:g1")
    add_game(db, "chesscom:g2")
    assert workers.run_once(db, ctx, "w")          # g1: engine dies mid-game, game requeued
    assert workers.run_once(db, ctx, "w")          # next claim gets a fresh engine
    assert workers.run_once(db, ctx, "w")
    assert len(made) == 2 and made[0].closed and ctx.engine_starts == 2
    assert {g["analysis_state"]["status"] for g in db.games.find()} == {"done"}


def test_engine_recycled_after_n_games(db, monkeypatch):
    monkeypatch.setattr(config, "ENGINE_RECYCLE_GAMES", 2)
    made = []
    ctx = workers.Context(db, factory=lambda: made.append(FakeEvaluator()) or made[-1])
    for i in range(3):
        add_game(db, f"chesscom:g{i}")
    for _ in range(3):
        assert workers.run_once(db, ctx, "w", job_types=["sync_player"])
    assert ctx.engine_starts == 2      # games 1-2 on the first engine, game 3 on a new one


def test_job_engine_death_released_without_attempt(db, monkeypatch):
    def boom(db_, job, ctx):
        raise EngineDied("dead")
    monkeypatch.setitem(workers.HANDLERS, "mine_game", "backend.tests.test_engine_recovery:_boom")
    globals()["_boom"] = boom
    jobs.enqueue(db, "mine_game", "mine:x:white", {"game_id": "x", "color": "white"})
    ctx = workers.Context(db, factory=FakeEvaluator)
    for n in range(1, config.ENGINE_MAX_CRASHES):
        workers._run_job(db, ctx, jobs.claim(db, "w"))
        j = db.jobs.find_one()
        assert j["status"] == "queued" and j["attempts"] == 0 and j["engine_crashes"] == n
    workers._run_job(db, ctx, jobs.claim(db, "w"))
    assert db.jobs.find_one()["status"] == "failed"


@pytest.mark.skipif(not config.STOCKFISH_PATH, reason="Stockfish not installed")
def test_real_stockfish_killed_mid_run_recovers(db):
    """End to end with the real engine: kill the process, the worker restarts it."""
    from backend.analysis.engine import Evaluator, MemoryCache

    ctx = workers.Context(db, factory=lambda: Evaluator(cache=MemoryCache()))
    add_game(db, "chesscom:g1")
    add_game(db, "chesscom:g2")
    old = ctx.evaluator
    old.engine.transport.kill()                       # simulate a crash / OOM kill
    for _ in range(200):                              # wait until python-chess notices (<= 10 s)
        if old.engine.protocol.returncode.done():
            break
        time.sleep(0.05)
    while workers.run_once(db, ctx, "w", job_types=["sync_player"]):
        pass
    assert ctx.engine_starts == 2 and ctx.evaluator is not old
    assert {g["analysis_state"]["status"] for g in db.games.find()} == {"done"}
    ctx.close()
