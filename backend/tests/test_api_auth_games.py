"""Auth (Chess.com code verification, dev login, Lichess PKCE) and games/sync endpoints."""
import datetime as dt
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from flask import Flask

from backend import config
from backend.api.common import JSONProvider
from backend.sync import chesscom
from backend.tests.test_sync import BASE, cc, months, raw_game, ts  # noqa: F401  (cc is a fixture)


@pytest.fixture
def app(db):
    try:
        from backend.app import create_app
        return create_app(db=db, testing=True)
    except ImportError:
        # TEMPORARY: stats/practice blueprints may not exist yet; mirror create_app with ours only.
        from backend import db as dbmod
        from backend.api import auth, games
        dbmod.set_db(db)
        a = Flask(__name__)
        a.json_provider_class = JSONProvider
        a.json = JSONProvider(a)
        a.config.update(SECRET_KEY="test", TESTING=True)
        a.register_blueprint(auth.bp)
        a.register_blueprint(games.bp)
        return a


def now():
    return dt.datetime.now(dt.timezone.utc)


def verify_flow(client, cc, username="Alice", games=None, chesscom_id=1, location_fmt="{code}"):
    code = client.post("/api/auth/chesscom/start", json={"username": username}).get_json()["code"]
    cur, _, _ = months()
    cc.player(username, games if games is not None else {cur: [raw_game("g1", end_time=ts(cur, 1))]},
              location=location_fmt.format(code=code), chesscom_id=chesscom_id)
    return code, client.post("/api/auth/chesscom/verify", json={"username": username})


# ---------------------------------------------------------------- auth

def test_start_returns_code(client, db):
    r = client.post("/api/auth/chesscom/start", json={"username": "Alice"})
    body = r.get_json()
    assert r.status_code == 200 and body["code"].startswith("CM-") and len(body["code"]) == 9
    assert body["code"] in body["instructions"] and body["expires_at"]
    v = db.verifications.find_one({"_id": body["code"]})
    assert v["username_lower"] == "alice"
    assert dt.timedelta(minutes=14) < v["expires_at"].replace(tzinfo=dt.timezone.utc) - now() <= dt.timedelta(minutes=15)
    assert client.post("/api/auth/chesscom/start", json={"username": "bad name!"}).status_code == 400


def test_verify_success_links_logs_in_and_queues_sync(client, db, cc):
    code, r = verify_flow(client, cc, location_fmt="Delhi {code}")
    assert r.status_code == 200, r.get_json()
    user = r.get_json()["user"]
    assert user["primary_player"] == "chesscom:ua"
    assert user["players"][0]["username"] == "Alice" and user["players"][0]["platform"] == "chesscom"
    u = db.users.find_one()
    assert u["linked_players"] == ["chesscom:ua"] and u["verifications"][0]["method"] == "location_code"
    job = db.jobs.find_one({"key": "sync:chesscom:ua"})
    assert job["type"] == "sync_player" and job["priority"] == 5 and job["payload"] == {"player_id": "chesscom:ua"}
    assert db.verifications.find_one({"_id": code}) is None          # single use
    me = client.get("/api/me").get_json()
    assert me["user_id"] == str(u["_id"]) and me["players"][0]["ratings"]["blitz"]["last"] == 1500


def test_verify_code_in_name_field_also_accepted(client, db, cc):
    code = client.post("/api/auth/chesscom/start", json={"username": "Alice"}).get_json()["code"]
    cur, _, _ = months()
    cc.player("Alice", {cur: [raw_game("g1", end_time=ts(cur, 1))]})
    cc.routes[f"{BASE}/player/alice"][1]["name"] = f"Alice {code.lower()}"
    assert client.post("/api/auth/chesscom/verify", json={"username": "Alice"}).status_code == 200


def test_verify_failure(client, db, cc):
    _, r = verify_flow(client, cc, location_fmt="Delhi")
    assert r.status_code == 400 and "error" in r.get_json()
    assert db.users.count_documents({}) == 0 and db.jobs.count_documents({}) == 0
    assert client.get("/api/me").status_code == 401


def test_verify_without_code_or_expired(client, db, cc):
    assert client.post("/api/auth/chesscom/verify", json={"username": "Alice"}).status_code == 400
    db.verifications.insert_one({"_id": "CM-AAAAAA", "username_lower": "alice",
                                 "expires_at": now() - dt.timedelta(minutes=1)})
    cc.player("Alice", {}, location="CM-AAAAAA")
    assert client.post("/api/auth/chesscom/verify", json={"username": "Alice"}).status_code == 400


def test_verify_unknown_user(client, cc):
    client.post("/api/auth/chesscom/start", json={"username": "ghost"})
    assert client.post("/api/auth/chesscom/verify", json={"username": "ghost"}).status_code == 404


def test_reverify_finds_existing_user(client, db, cc):
    verify_flow(client, cc)
    client.post("/api/auth/logout")
    _, r = verify_flow(client, cc)
    assert r.status_code == 200 and db.users.count_documents({}) == 1
    assert len(db.users.find_one()["verifications"]) == 2


def test_b_signs_up_after_a_mines_existing_games(client, db, cc):
    cur, _, _ = months()
    db.games.insert_one({"_id": "chesscom:g1", "rules": "chess", "white": {"player_id": "chesscom:ua"},
                         "black": {"player_id": "chesscom:ub"},
                         "analysis_state": {"status": "done", "version": config.ANALYSIS_VERSION},
                         "analysis": {"mined": {"white": True, "black": False}}})
    _, r = verify_flow(client, cc, username="Bob", chesscom_id=2,
                       games={cur: [raw_game("g1", end_time=ts(cur, 1))]})
    assert r.status_code == 200 and r.get_json()["user"]["primary_player"] == "chesscom:ub"
    keys = {j["key"] for j in db.jobs.find({"type": "mine_game"})}
    assert keys == {"mine:chesscom:g1:black"}


def test_no_games_yet_gets_provisional_id(client, db, cc):
    _, r = verify_flow(client, cc, username="Newbie", games={})
    assert r.get_json()["user"]["primary_player"] == "chesscom:name:newbie"


def test_dev_login_gated(client, db, cc, monkeypatch):
    cur, _, _ = months()
    cc.player("Alice", {cur: [raw_game("g1", end_time=ts(cur, 1))]})
    monkeypatch.delenv("DEV_LOGIN", raising=False)
    assert client.post("/api/auth/dev-login", json={"username": "alice"}).status_code == 404
    monkeypatch.setenv("DEV_LOGIN", "1")
    r = client.post("/api/auth/dev-login", json={"username": "alice"})
    assert r.status_code == 200 and r.get_json()["user"]["primary_player"] == "chesscom:ua"
    assert db.users.find_one()["verifications"][0]["method"] == "dev"


def test_logout(client, login):
    login(["chesscom:ua"])
    assert client.get("/api/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401


def test_lichess_pkce(client, db):
    r = client.get("/api/auth/lichess/login")
    assert r.status_code == 302
    q = parse_qs(urlparse(r.headers["Location"]).query)
    assert r.headers["Location"].startswith("https://lichess.org/oauth?")
    assert q["code_challenge_method"] == ["S256"] and q["response_type"] == ["code"] and q["code_challenge"]
    state = q["state"][0]
    assert client.get("/api/auth/lichess/callback?code=c&state=wrong").status_code == 400

    client.get("/api/auth/lichess/login")
    with client.session_transaction() as s:
        state, verifier = s["lichess_pkce"]["state"], s["lichess_pkce"]["verifier"]
    tok = mock.Mock(status_code=200, json=lambda: {"access_token": "T"})
    acct = mock.Mock(status_code=200, json=lambda: {"id": "alice", "username": "Alice"})
    with mock.patch("backend.api.auth.requests.post", return_value=tok) as post, \
            mock.patch("backend.api.auth.requests.get", return_value=acct), \
            mock.patch("backend.api.auth.requests.delete"):
        r = client.get(f"/api/auth/lichess/callback?code=c&state={state}")
    assert r.status_code == 302
    assert post.call_args.kwargs["data"]["code_verifier"] == verifier
    u = db.users.find_one()
    assert u["linked_players"] == ["lichess:alice"] and u["verifications"][0]["method"] == "oauth"
    assert client.get("/api/me").get_json()["players"][0]["platform"] == "lichess"


# ---------------------------------------------------------------- games

def game(uuid, white, black, winner="white", end_day=1, time_class="rapid", analysed=False, **extra):
    g = {"_id": f"chesscom:{uuid}", "platform": "chesscom", "url": f"u/{uuid}", "pgn": '[ECO "C20"]\n1. e4 *',
         "time_control": "600", "time_class": time_class, "rules": "chess",
         "end_time": dt.datetime(2026, 9, end_day, tzinfo=dt.timezone.utc),
         "white": {"player_id": white, "username": white[-1].upper(), "rating": 1500, "result": "win"},
         "black": {"player_id": black, "username": black[-1].upper(), "rating": 1400, "result": "resigned"},
         "result": {"winner": winner, "termination": "resign"},
         "chesscom_accuracies": {"white": 88.0, "black": 71.0}, "analysis_priority": 1}
    if analysed:
        g["analysis_state"] = {"status": "done", "version": config.ANALYSIS_VERSION}
        g["analysis"] = {"accuracy": {"white": 90.0, "black": 60.0},
                         "opening": {"eco": "C20", "name": "King's Pawn Game", "family": "King's Pawn Game"}}
    g.update(extra)
    return g


A, B, C = "chesscom:a", "chesscom:b", "chesscom:c"


@pytest.fixture
def seeded(db):
    db.games.insert_many([
        game("1", A, C, "white", 1, analysed=True),      # A wins as white
        game("2", C, A, "white", 2),                     # A loses as black
        game("3", A, C, None, 3, time_class="blitz"),    # draw
        game("4", B, C, "white", 4),                     # not A's
    ])
    db.game_moves.insert_one({"_id": "chesscom:1", "version": config.ANALYSIS_VERSION, "moves": [{"ply": 1}]})


def ids(r):
    return [i["id"] for i in r.get_json()["items"]]


def test_games_list_and_filters(client, login, seeded):
    login([A])
    r = client.get("/api/games")
    body = r.get_json()
    assert body["total"] == 3 and ids(r) == ["chesscom:3", "chesscom:2", "chesscom:1"]
    first = {i["id"]: i for i in body["items"]}
    lost = first["chesscom:2"]
    assert lost["color"] == "black" and lost["result"] == "loss" and lost["opponent"] == {"username": "C", "rating": 1500}
    assert lost["accuracy"] == 71.0 and lost["opponent_accuracy"] == 88.0 and lost["analysed"] is False
    won = first["chesscom:1"]
    assert won["accuracy"] == 90.0 and won["opening"]["family"] == "King's Pawn Game" and won["analysed"] is True
    assert first["chesscom:3"]["result"] == "draw" and first["chesscom:3"]["opening"]["eco"] == "C20"

    assert ids(client.get("/api/games?result=win")) == ["chesscom:1"]
    assert ids(client.get("/api/games?result=loss")) == ["chesscom:2"]
    assert ids(client.get("/api/games?result=draw")) == ["chesscom:3"]
    assert ids(client.get("/api/games?color=black")) == ["chesscom:2"]
    assert ids(client.get("/api/games?color=white&result=loss")) == []
    assert ids(client.get("/api/games?time_class=blitz")) == ["chesscom:3"]
    assert ids(client.get("/api/games?opening=King's Pawn Game")) == ["chesscom:1"]
    r = client.get("/api/games?page=2&page_size=2").get_json()
    assert r["total"] == 3 and r["page"] == 2 and [i["id"] for i in r["items"]] == ["chesscom:1"]


def test_games_scoping(client, login, db, seeded):
    db.users.insert_one({"linked_players": [B], "primary_player": B})
    login([A])
    assert client.get(f"/api/games?player={B}").status_code == 403
    assert client.get("/api/games/chesscom:4").status_code == 403
    assert client.get(f"/api/games/chesscom:1?player={B}").status_code == 403


def test_games_requires_login(client):
    assert client.get("/api/games").status_code == 401
    assert client.get("/api/sync/status").status_code == 401


def test_game_detail(client, login, seeded):
    login([A])
    r = client.get("/api/games/chesscom:1")
    body = r.get_json()
    assert r.status_code == 200
    assert body["game"]["id"] == "chesscom:1" and body["game"]["color"] == "white" and body["game"]["pgn"]
    assert body["game"]["white"]["player_id"] == A and body["analysis"]["accuracy"]["white"] == 90.0
    assert body["moves"] == [{"ply": 1}]
    r = client.get("/api/games/chesscom:2").get_json()
    assert r["game"]["color"] == "black" and r["analysis"] is None and r["moves"] is None
    assert client.get("/api/games/chesscom:nope").status_code == 404


def test_sync_endpoints(client, login, db, seeded):
    login([A, "lichess:a"])
    db.players.insert_one({"_id": A, "platform": "chesscom", "username": "A", "username_lower": "a",
                           "sync": {"status": "idle", "games_total": 3, "imported": 3}})
    r = client.post("/api/sync").get_json()
    assert r["queued"] == [A]
    assert db.jobs.find_one({"key": f"sync:{A}"})["payload"] == {"player_id": A}
    st = {p["player_id"]: p for p in client.get("/api/sync/status").get_json()["players"]}
    a = st[A]
    assert a["status"] == "queued" and a["imported"] == 3 and a["analysed"] == 1 and a["pending"] == 2
    assert a["eta_seconds"] == 40      # 2 pending x 20 s / 1 worker
    # two workers active recently -> half the ETA
    db.games.update_one({"_id": "chesscom:4"}, {"$set": {"analysis_state": {
        "status": "running", "worker": "w1", "started_at": now()}}})
    db.jobs.update_one({"key": f"sync:{A}"}, {"$set": {"worker": "w2", "started_at": now()}})
    a = {p["player_id"]: p for p in client.get("/api/sync/status").get_json()["players"]}[A]
    assert a["status"] == "queued" and a["eta_seconds"] == 20


def test_sync_status_progress_details(client, login, db):
    """Stage, live/recent games, measured rate and the no-worker warning."""
    import datetime as dt
    t = now()
    login([A])
    db.players.insert_one({"_id": A, "platform": "chesscom", "username": "A", "username_lower": "a",
                           "sync": {"status": "idle"}})
    base = {"rules": "chess", "pgn": "", "time_class": "blitz",
            "white": {"player_id": A, "username": "A"}, "black": {"player_id": "chesscom:Z", "username": "Z"},
            "result": {"winner": "white"}}
    db.games.insert_many([
        {**base, "_id": "chesscom:d1", "end_time": t, "analysis": {"accuracy": {"white": 88.0}},
         "analysis_state": {"status": "done", "version": 99, "at": t - dt.timedelta(minutes=1)}},
        {**base, "_id": "chesscom:d2", "end_time": t, "analysis_state": {"status": "done", "version": 99,
                                                                          "at": t - dt.timedelta(minutes=2)}},
        {**base, "_id": "chesscom:p1", "end_time": t},
        {**base, "_id": "chesscom:p2", "end_time": t},
    ])
    s = client.get("/api/sync/status").get_json()["players"][0]
    assert s["stage"] == "analysing" and s["imported"] == 4 and s["analysed"] == 2 and s["pending"] == 2
    assert s["recent"][0]["id"] == "chesscom:d1" and s["recent"][0]["accuracy"] == 88.0
    assert s["rate_per_min"] and s["eta_seconds"] > 0
    assert s["worker_missing"] is False          # games finished recently, so a worker is alive

    # nothing finished recently, nothing running, no workers -> warn
    db.games.update_many({"analysis_state.status": "done"},
                         {"$set": {"analysis_state.at": t - dt.timedelta(hours=1)}})
    s = client.get("/api/sync/status").get_json()["players"][0]
    assert s["worker_missing"] is True and s["rate_per_min"] is None

    # a worker picks up a game -> it is reported as current
    db.games.update_one({"_id": "chesscom:p1"}, {"$set": {"analysis_state": {
        "status": "running", "worker": "w1", "started_at": t}}})
    s = client.get("/api/sync/status").get_json()["players"][0]
    assert [g["id"] for g in s["current"]] == ["chesscom:p1"] and s["worker_missing"] is False

    db.games.update_many({}, {"$set": {"analysis_state": {"status": "done", "version": 99, "at": t}}})
    assert client.get("/api/sync/status").get_json()["players"][0]["stage"] == "done"


def test_verify_saves_history_choice(client, db, cc):
    code = client.post("/api/auth/chesscom/start", json={"username": "Alice"}).get_json()["code"]
    cur, _, _ = months()
    cc.player("Alice", {cur: [raw_game("g1", end_time=ts(cur, 1))]}, location=code)
    assert client.post("/api/auth/chesscom/verify", json={"username": "Alice", "max_games": "nope"}).status_code == 400
    r = client.post("/api/auth/chesscom/verify", json={"username": "Alice", "max_games": 250})
    assert r.status_code == 200
    assert db.players.find_one({"_id": "chesscom:ua"})["sync"]["max_games"] == 250
    assert r.get_json()["user"]["history"]["default"] == config.HISTORY_DEFAULT_CHOICE


def test_sync_with_history_choice(client, login, db, seeded):
    login([A])
    db.players.insert_one({"_id": A, "platform": "chesscom", "username": "A", "username_lower": "a",
                           "sync": {"status": "idle"}})
    assert client.post("/api/sync", json={"max_games": 0}).status_code == 400
    assert client.post("/api/sync", json={"max_games": 500}).get_json()["queued"] == [A]
    assert db.players.find_one({"_id": A})["sync"]["max_games"] == 500
    st = client.get("/api/sync/status").get_json()["players"][0]
    assert st["max_games"] == 500 and st["max_games_chosen"] is True
