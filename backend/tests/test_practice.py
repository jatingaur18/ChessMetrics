"""Practice: FSRS deck rules, answer checking, endpoints, per-user isolation."""
import datetime as dt

import pytest
from flask import Flask
from fsrs import Rating

from backend import config, db as dbmod
from backend.api.common import JSONProvider
from backend.api.practice import bp, check_answer
from backend.practice import srs
from backend.tests.fakes import FakeEvaluator
from backend.tests.test_mining import (PHILIDOR, PHILIDOR_LINE, PRE_PHILIDOR, START, philidor_overrides, row,
                                       run_job, seed_game)

NOW = dt.datetime.now(dt.timezone.utc)
OLD = NOW - dt.timedelta(days=3)


@pytest.fixture
def app(db):
    """Only the practice blueprint, configured like create_app (overrides conftest's `app`)."""
    dbmod.set_db(db)
    a = Flask(__name__)
    a.json_provider_class = JSONProvider
    a.json = JSONProvider(a)
    a.config.update(SECRET_KEY=config.SECRET_KEY, TESTING=True)
    a.register_blueprint(bp)
    return a


def add_mistake(db, mid, player="chesscom:A", mode="unique", loss=30.0, end_time=OLD, **extra):
    ex = ({"mode": "unique", "start_fen": PHILIDOR, "solution": PHILIDOR_LINE, "accept": []} if mode == "unique"
          else {"mode": "retry", "start_fen": START, "solution": [], "accept": ["e2e4", "d2d4"]})
    doc = {"_id": mid, "game_id": mid.rsplit(":", 1)[0], "ply": 5, "player_id": player, "color": "white",
           "end_time": end_time, "loss": loss, "kind": "missed_tactic" if mode == "unique" else "positional",
           "motifs": ["fork"], "phase": "middlegame", "opening_family": "Italian Game", "played_san": "Kf2",
           "exercise": ex, **extra}
    db.mistakes.insert_one(doc)
    return doc


# --- pure helpers --------------------------------------------------------------------

def test_rating_mapping():
    assert srs.rating_for(False) == Rating.Again
    assert srs.rating_for(True, hint_used=True) == Rating.Hard
    assert srs.rating_for(True, wrong_first=True) == Rating.Hard
    assert srs.rating_for(True, ms=5000, median_ms=10000) == Rating.Good
    assert srs.rating_for(True, ms=2000, median_ms=10000) == Rating.Easy
    assert srs.rating_for(True, ms=2000, median_ms=None) == Rating.Good


def test_check_answer_unique_stepwise():
    ex = {"mode": "unique", "start_fen": PHILIDOR, "solution": PHILIDOR_LINE, "accept": []}
    assert check_answer(ex, ["d5g8"]) == ("continue", "d8g8")
    assert check_answer(ex, ["d5g8", "h6f7"]) == ("correct", None)
    assert check_answer(ex, ["d5d8"])[0] == "correct"       # Qxd8# also mates: any mate is accepted
    assert check_answer(ex, ["g1f1"])[0] == "wrong"
    assert check_answer(ex, ["zz"])[0] == "wrong"


def test_check_answer_retry():
    ex = {"mode": "retry", "start_fen": START, "solution": [], "accept": ["e2e4", "d2d4"]}
    assert check_answer(ex, ["d2d4"])[0] == "correct"
    assert check_answer(ex, ["g1h3"])[0] == "wrong"


# --- deck rules ----------------------------------------------------------------------

def test_next_hides_answers_and_recent_games(client, login, db):
    add_mistake(db, "chesscom:g1:5")
    add_mistake(db, "chesscom:g2:5", end_time=NOW - dt.timedelta(hours=2))   # game just ended
    add_mistake(db, "chesscom:g3:5", player="chesscom:Z")                     # someone else's
    login(["chesscom:A"])
    cards = client.get("/api/practice/next").get_json()["cards"]
    assert [c["mistake_id"] for c in cards] == ["chesscom:g1:5"]
    c = cards[0]
    assert c["is_new"] and c["mode"] == "unique" and c["start_fen"] == PHILIDOR
    assert "solution" not in c and "accept" not in c and "exercise" not in c


def test_daily_new_cap_and_priority(client, login, db):
    for i, loss in enumerate([10, 50, 30, 20, 40]):
        add_mistake(db, f"chesscom:g{i}:5", loss=float(loss))
    uid = login(["chesscom:A"])
    db.users.update_one({"_id": uid}, {"$set": {"settings.daily_new_cards": 2}})
    cards = client.get("/api/practice/next").get_json()["cards"]
    assert [c["mistake_id"] for c in cards] == ["chesscom:g1:5", "chesscom:g4:5"]   # loss 50, 40
    assert db.srs_cards.count_documents({"user_id": uid}) == 2
    again = client.get("/api/practice/next").get_json()["cards"]      # served cards come back as due
    assert {c["mistake_id"] for c in again} == {"chesscom:g1:5", "chesscom:g4:5"}
    assert db.srs_cards.count_documents({"user_id": uid}) == 2


def test_due_cards_come_first(client, login, db):
    add_mistake(db, "chesscom:old:5", loss=5.0)
    add_mistake(db, "chesscom:new:5", loss=90.0)
    uid = login(["chesscom:A"])
    user = db.users.find_one({"_id": uid})
    card = srs.ensure_card(db, user, db.mistakes.find_one({"_id": "chesscom:old:5"}), NOW - dt.timedelta(days=5))
    srs.review(db, card, Rating.Good, NOW - dt.timedelta(days=5))
    db.srs_cards.update_one({"_id": card["_id"]}, {"$set": {"due": NOW - dt.timedelta(days=1)}})
    cards = client.get("/api/practice/next").get_json()["cards"]
    assert [(c["mistake_id"], c["is_new"]) for c in cards] == [("chesscom:old:5", False), ("chesscom:new:5", True)]


# --- answering ------------------------------------------------------------------------

def test_answer_unique_flow(client, login, db):
    add_mistake(db, "chesscom:g1:5")
    uid = login(["chesscom:A"])
    client.get("/api/practice/next")
    r = client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["d5g8"], "ms": 3000}).get_json()
    assert r == {"correct": True, "done": False, "expected_reply": "d8g8", "rating": None, "next_due": None}
    assert db.review_log.count_documents({}) == 0                  # intermediate steps don't review
    r = client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["d5g8", "h6f7"], "ms": 6000}).get_json()
    assert r["correct"] and r["done"] and r["rating"] == int(Rating.Good) and r["solution"] == PHILIDOR_LINE
    log = db.review_log.find_one()
    assert log["user_id"] == uid and log["first_try_uci"] == "d5g8" and log["ms"] == 6000 and log["correct"]
    card = db.srs_cards.find_one({"user_id": uid})
    assert card["reps"] == 1 and card["fsrs"]["last_review"] is not None


def test_answer_wrong_reveals_and_hint_is_hard(client, login, db):
    add_mistake(db, "chesscom:g1:5")
    add_mistake(db, "chesscom:g2:5", mode="retry")
    login(["chesscom:A"])
    r = client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["g1f1"]}).get_json()
    assert not r["correct"] and r["done"] and r["solution"] == PHILIDOR_LINE and r["rating"] == int(Rating.Again)
    r = client.post("/api/practice/chesscom:g2:5/answer", json={"moves": ["d2d4"], "hint_used": True}).get_json()
    assert r["correct"] and r["rating"] == int(Rating.Hard) and r["accept"] == ["e2e4", "d2d4"]


def test_answer_fast_is_easy(client, login, db):
    add_mistake(db, "chesscom:g1:5", mode="retry")
    uid = login(["chesscom:A"])
    db.review_log.insert_many([{"user_id": uid, "mistake_id": "x", "correct": True, "ms": 10_000,
                                "reviewed_at": NOW - dt.timedelta(days=1)} for _ in range(5)])
    r = client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["e2e4"], "ms": 2000}).get_json()
    assert r["rating"] == int(Rating.Easy)


def test_answer_validation_and_ownership(client, login, db):
    add_mistake(db, "chesscom:g1:5", player="chesscom:Z")
    add_mistake(db, "chesscom:g2:5")
    login(["chesscom:A"])
    assert client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["d5g8"]}).status_code == 404
    assert client.post("/api/practice/chesscom:g2:5/answer", json={"moves": []}).status_code == 400
    assert client.get("/api/practice/next").status_code == 200


def test_requires_login(client):
    assert client.get("/api/practice/next").status_code == 401


# --- hint, suspend, stats, mistakes ----------------------------------------------------

def test_hint(client, login, db):
    add_mistake(db, "chesscom:g1:5")
    login(["chesscom:A"])
    assert client.get("/api/practice/hint/chesscom:g1:5").get_json() == {"hint": {"from_square": "d5", "piece": "q"}}
    assert client.get("/api/practice/hint/chesscom:g1:5?step=1").get_json() == {"hint": {"from_square": "h6", "piece": "n"}}


def test_suspend(client, login, db):
    add_mistake(db, "chesscom:g1:5")
    uid = login(["chesscom:A"])
    assert client.post("/api/practice/chesscom:g1:5/suspend").status_code == 200
    assert db.srs_cards.find_one({"user_id": uid})["suspended"] is True
    assert client.get("/api/practice/next").get_json()["cards"] == []


def test_stats(client, login, db):
    add_mistake(db, "chesscom:g1:5", mode="retry")
    add_mistake(db, "chesscom:g2:5", mode="retry")
    uid = login(["chesscom:A"])
    db.review_log.insert_one({"user_id": uid, "mistake_id": "x", "correct": False, "ms": 1,
                              "reviewed_at": NOW - dt.timedelta(days=1)})
    s = client.get("/api/practice/stats").get_json()
    assert s == {"due_now": 0, "new_available": 2, "reviewed_today": 0, "streak_days": 1, "retention": 0.0}
    client.post("/api/practice/chesscom:g1:5/answer", json={"moves": ["e2e4"]})
    s = client.get("/api/practice/stats").get_json()
    assert s["reviewed_today"] == 1 and s["streak_days"] == 2 and s["retention"] == 0.5
    assert s["new_available"] == 1


def test_mistakes_list(client, login, db):
    add_mistake(db, "chesscom:g1:5", mode="unique")
    add_mistake(db, "chesscom:g2:5", mode="retry", motifs=["pin"])
    login(["chesscom:A"])
    r = client.get("/api/mistakes").get_json()
    assert r["total"] == 2
    assert all("solution" not in m["exercise"] and "accept" not in m["exercise"] for m in r["items"])
    assert client.get("/api/mistakes?kind=positional").get_json()["total"] == 1
    assert client.get("/api/mistakes?motif=pin").get_json()["total"] == 1
    assert client.get("/api/mistakes?player=chesscom:Z").status_code == 403


# --- two app users who played each other --------------------------------------------------

def test_two_users_shared_game_isolated(client, login, db):
    rows = [row(1, START, "g1h3", "inaccuracy", 6.0, best_uci="e2e4"),
            row(2, PRE_PHILIDOR, "c8d8", "blunder", 60.0, best_uci="c8c1"),
            row(3, PHILIDOR, "g1f2", "blunder", 70.0, best_uci="d5g8")]
    seed_game(db, "chesscom:g1", rows, white="chesscom:A", black="chesscom:B")
    ev = FakeEvaluator(philidor_overrides())

    run_job(db, "chesscom:g1", "white", ev)
    assert {m["player_id"] for m in db.mistakes.find()} == {"chesscom:A"}
    assert {m["ply"] for m in db.mistakes.find()} == {1, 3}
    run_job(db, "chesscom:g1", "black", ev)
    assert db.mistakes.find_one({"_id": "chesscom:g1:2"})["player_id"] == "chesscom:B"
    assert db.mistakes.count_documents({"player_id": "chesscom:A"}) == 2   # white's mistakes unchanged

    ua = login(["chesscom:A"])
    a_cards = client.get("/api/practice/next").get_json()["cards"]
    ub = login(["chesscom:B"])
    b_cards = client.get("/api/practice/next").get_json()["cards"]
    assert {c["mistake_id"] for c in a_cards} == {"chesscom:g1:1", "chesscom:g1:3"}
    assert {c["mistake_id"] for c in b_cards} == {"chesscom:g1:2"}
    assert {c["player_id"] for c in db.srs_cards.find({"user_id": ua})} == {"chesscom:A"}
    assert {c["player_id"] for c in db.srs_cards.find({"user_id": ub})} == {"chesscom:B"}

    # B can't answer A's exercise; B's review doesn't touch A's cards
    assert client.post("/api/practice/chesscom:g1:3/answer", json={"moves": ["d5g8"]}).status_code == 404
    client.post("/api/practice/chesscom:g1:2/answer", json={"moves": ["c8c1"]})
    assert db.review_log.count_documents({"user_id": ub}) == 1
    assert db.review_log.count_documents({"user_id": ua}) == 0
    assert all(c["reps"] == 0 for c in db.srs_cards.find({"user_id": ua}))


def test_next_filters_narrow_but_never_widen(db, client, login):
    from backend.practice import srs
    import datetime as dt
    old = srs.now_utc() - dt.timedelta(days=3)
    base = {"end_time": old, "loss": 20, "ply": 9, "game_id": "chesscom:g", "phase": "middlegame", "color": "white",
            "exercise": {"mode": "retry", "start_fen": "8/8/8/8/8/8/8/K6k w - - 0 1", "accept": ["a1a2"]}}
    db.mistakes.insert_many([
        {**base, "_id": "chesscom:g:9", "player_id": "chesscom:ME", "motifs": ["fork"], "kind": "missed_tactic"},
        {**base, "_id": "chesscom:g:11", "player_id": "chesscom:ME", "motifs": ["pin"], "kind": "missed_tactic"},
        {**base, "_id": "chesscom:h:9", "player_id": "chesscom:OTHER", "motifs": ["fork"], "kind": "missed_tactic"},
    ])
    login(["chesscom:ME"])
    ids = [c["mistake_id"] for c in client.get("/api/practice/next?motif=fork").get_json()["cards"]]
    assert ids == ["chesscom:g:9"]
    ids = [c["mistake_id"] for c in client.get("/api/practice/next?motif=fork&player=chesscom:OTHER").get_json()["cards"]]
    assert "chesscom:h:9" not in ids
