import mongomock
import pytest

from backend import config, jobs, pipeline
from backend.db import ensure_indexes
from backend.tests.fakes import SCHOLARS_MATE, FakeEvaluator


@pytest.fixture
def db():
    d = mongomock.MongoClient(tz_aware=True).db
    ensure_indexes(d)
    d.users.drop_indexes()   # mongomock can't do unique multikey indexes; real MongoDB can
    return d


def upsert_game(db, uuid="g1"):
    """What both players' syncs do: insert-if-absent keyed by the Chess.com game uuid."""
    db.games.update_one({"_id": f"chesscom:{uuid}"}, {"$setOnInsert": {
        "pgn": SCHOLARS_MATE, "rules": "chess", "end_time": 100, "analysis_priority": 0,
        "analysis_rank": 0, "analysis_state": {"status": "pending"},
        "white": {"player_id": "chesscom:A"}, "black": {"player_id": "chesscom:B"}}}, upsert=True)


def test_shared_game_stored_and_analysed_once(db):
    db.users.insert_many([{"linked_players": ["chesscom:A"]}, {"linked_players": ["chesscom:B"]}])
    upsert_game(db)          # A syncs
    upsert_game(db)          # B syncs the same game later
    assert db.games.count_documents({}) == 1

    first = pipeline.claim_next_game(db, "w1")
    second = pipeline.claim_next_game(db, "w2")      # racing worker gets nothing
    assert first is not None and second is None

    ev = FakeEvaluator()
    assert pipeline.analyse_claimed(db, first, ev) == "done"
    assert pipeline.claim_next_game(db, "w3") is None  # done at current version -> never again
    assert db.game_moves.count_documents({}) == 1

    g = db.games.find_one()
    assert g["analysis"]["accuracy"]["white"] is not None and g["analysis"]["accuracy"]["black"] is not None
    # follow-ups: stats for both players, mining for both registered colours
    keys = {j["key"] for j in db.jobs.find()}
    assert {"stats:chesscom:A", "stats:chesscom:B",
            "mine:chesscom:g1:white", "mine:chesscom:g1:black"} <= keys


def test_only_registered_colours_are_mined(db):
    db.users.insert_one({"linked_players": ["chesscom:A"]})
    upsert_game(db)
    g = pipeline.claim_next_game(db, "w1")
    pipeline.analyse_claimed(db, g, FakeEvaluator())
    keys = {j["key"] for j in db.jobs.find({"type": "mine_game"})}
    assert keys == {"mine:chesscom:g1:white"}
    # B signs up later: only B's side is queued, A's side is not redone
    db.users.insert_one({"linked_players": ["chesscom:B"]})
    pipeline.enqueue_unmined_for_player(db, "chesscom:B")
    keys = {j["key"] for j in db.jobs.find({"type": "mine_game"})}
    assert keys == {"mine:chesscom:g1:white", "mine:chesscom:g1:black"}


def test_version_bump_reanalyses_once(db, monkeypatch):
    upsert_game(db)
    pipeline.analyse_claimed(db, pipeline.claim_next_game(db, "w1"), FakeEvaluator())
    monkeypatch.setattr(config, "ANALYSIS_VERSION", config.ANALYSIS_VERSION + 1)
    pipeline.migrate_queue(db)     # runs at worker / API start (ensure_indexes)
    st = db.games.find_one()["analysis_state"]
    assert st["status"] == "done" and st["stale"] is True   # still served to dashboards meanwhile
    pipeline.migrate_queue(db)     # idempotent: flagged once per version
    g = pipeline.claim_next_game(db, "w1")
    assert g is not None and pipeline.claim_next_game(db, "w2") is None
    assert "stale" not in g["analysis_state"]
    assert pipeline.analyse_claimed(db, g, FakeEvaluator()) == "done"
    assert pipeline.claim_next_game(db, "w3") is None


def test_claim_filter_is_fully_indexable():
    """Regression: an {"analysis_state": {"$exists": False}} branch forces a COLLSCAN per claim."""
    for branch in pipeline.claimable_filter()["$or"]:
        assert set(branch) & {"analysis_state.status", "analysis_state.stale"}
        assert "analysis_state" not in branch


def test_legacy_games_migrated_once(db):
    db.meta.delete_many({})
    db.games.insert_one({"_id": "old", "pgn": SCHOLARS_MATE, "rules": "chess", "end_time": 1,
                         "white": {"player_id": "chesscom:A"}, "black": {"player_id": "chesscom:B"}})
    db.games.insert_one({"_id": "v960", "rules": "chess960", "end_time": 2})
    pipeline.migrate_queue(db)
    old = db.games.find_one({"_id": "old"})
    assert old["analysis_state"] == {"status": "pending"} and old["analysis_rank"] == pipeline.LEGACY_RANK
    assert "analysis_state" not in db.games.find_one({"_id": "v960"})
    assert pipeline.claim_next_game(db, "w")["_id"] == "old"


def test_queue_round_robins_between_users(db):
    """User A imported 3 recent games, user B 1 older game: B's newest is not stuck behind A's history."""
    def add(gid, rank, end_time, pid):
        db.games.insert_one({"_id": gid, "pgn": SCHOLARS_MATE, "rules": "chess", "end_time": end_time,
                             "analysis_priority": 2, "analysis_rank": rank,
                             "analysis_state": {"status": "pending"},
                             "white": {"player_id": pid}, "black": {"player_id": "chesscom:X"}})
    add("a0", 0, 300, "chesscom:A")
    add("a1", 1, 290, "chesscom:A")
    add("a2", 2, 280, "chesscom:A")
    add("b0", 0, 100, "chesscom:B")
    order = [pipeline.claim_next_game(db, "w")["_id"] for _ in range(4)]
    assert order == ["a0", "b0", "a1", "a2"]


def test_no_stats_job_for_unregistered_opponent(db):
    db.users.insert_one({"linked_players": ["chesscom:A"]})
    upsert_game(db)
    pipeline.analyse_claimed(db, pipeline.claim_next_game(db, "w1"), FakeEvaluator())
    keys = {j["key"] for j in db.jobs.find({"type": "stats_player"})}
    assert keys == {"stats:chesscom:A"}
    # B registers later: their stats get built
    db.users.insert_one({"linked_players": ["chesscom:B"]})
    pipeline.enqueue_unmined_for_player(db, "chesscom:B")
    assert db.jobs.find_one({"key": "stats:chesscom:B"}) is not None


def test_failure_keeps_game_claimable_later(db):
    upsert_game(db)

    class Boom(FakeEvaluator):
        def evaluate(self, *a, **k):
            raise RuntimeError("engine died")

    assert pipeline.analyse_claimed(db, pipeline.claim_next_game(db, "w1"), Boom()) == "failed"
    st = db.games.find_one()["analysis_state"]
    assert st["status"] == "failed" and st["attempts"] == 1 and st["version"] == 0


def test_job_dedup_by_key(db):
    jobs.enqueue(db, "stats_player", "stats:P", {"player_id": "P"})
    jobs.enqueue(db, "stats_player", "stats:P", {"player_id": "P"})
    assert db.jobs.count_documents({}) == 1
    j = jobs.claim(db, "w", ["stats_player"])
    assert j and jobs.claim(db, "w2", ["stats_player"]) is None
    jobs.complete(db, j)
    jobs.enqueue(db, "stats_player", "stats:P", {"player_id": "P"})   # re-queue after done
    assert db.jobs.find_one()["status"] == "queued"


def test_worker_prefers_analysis_over_mining_and_fresh_stats(db):
    import datetime as dt
    from backend import workers

    upsert_game(db)
    jobs.enqueue(db, "mine_game", "mine:x:white", {"game_id": "x", "color": "white"})
    jobs.enqueue(db, "stats_player", "stats:P", {"player_id": "P"})        # fresh: not due yet
    assert workers.run_once(db, workers.Context(db, factory=FakeEvaluator), "w")
    assert db.games.find_one()["analysis_state"]["status"] == "done"       # the game went first
    assert db.jobs.find_one({"key": "stats:P"})["status"] == "queued"
    # a stats job that has waited STATS_EVERY seconds runs before more analysis
    db.jobs.update_one({"key": "stats:P"}, {"$set": {"created_at": jobs.now() - dt.timedelta(minutes=5)}})
    upsert_game(db, "g2")
    claimed = jobs.claim(db, "probe", ["stats_player"], created_before=jobs.now() - dt.timedelta(seconds=60))
    assert claimed and claimed["key"] == "stats:P"
