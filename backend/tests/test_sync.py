"""Chess.com sync: normalization, HTTP etiquette, ETags, dedup across players, caps, priorities."""
import datetime as dt
import threading
import time

import pytest
import requests

from backend import config
from backend.sync import chesscom
from backend.tests.fakes import SCHOLARS_MATE

BASE = chesscom.BASE


class FakeResp:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data, headers or {}

    def json(self):
        return self._data


class FakeChessCom:
    """Stands in for requests.Session: routes URL -> JSON, honours If-None-Match."""

    def __init__(self):
        self.routes, self.calls = {}, []

    def add(self, url, data, etag=None, status=200):
        self.routes[url] = (status, data, etag)

    def get(self, url, headers=None, timeout=None):
        assert timeout == chesscom.TIMEOUT
        headers = dict(headers or {})
        self.calls.append((url, headers))
        r = self.routes.get(url)
        if r is None:
            return FakeResp(404, {"code": 0})
        if callable(r):
            return r(headers)
        status, data, etag = r
        if etag and headers.get("If-None-Match") == etag:
            return FakeResp(304, None, {"ETag": etag})
        return FakeResp(status, data, {"ETag": etag} if etag else {})

    def urls(self):
        return [u for u, _ in self.calls]

    def player(self, username, months, location=None, chesscom_id=1):
        """Register profile/stats/archives and month archives {"YYYY/MM": [games]}."""
        u = username.lower()
        self.add(f"{BASE}/player/{u}", {"player_id": chesscom_id, "username": u, "avatar": f"https://img/{u}",
                                        "country": "https://api.chess.com/pub/country/IN",
                                        "location": location, "url": f"https://www.chess.com/member/{u}"})
        self.add(f"{BASE}/player/{u}/stats", {"chess_blitz": {"last": {"rating": 1500}, "best": {"rating": 1600},
                                                              "record": {"win": 3, "loss": 2, "draw": 1}}})
        urls = [f"{BASE}/player/{u}/games/{m}" for m in sorted(months)]
        self.add(f"{BASE}/player/{u}/games/archives", {"archives": urls})
        for m, url in zip(sorted(months), urls):
            self.add(url, {"games": months[m]}, etag=f'"{u}-{m}"')
        return urls


@pytest.fixture
def cc(monkeypatch):
    fake = FakeChessCom()
    monkeypatch.setattr(chesscom, "_session", fake)
    monkeypatch.setattr(chesscom, "_sleep", lambda s: None)
    return fake


def raw_game(uuid, white=("Alice", "ua"), black=("Bob", "ub"), result=("win", "resigned"),
             end_time=1_700_000_000, accuracies=None, rules="chess"):
    g = {"url": f"https://www.chess.com/game/live/{uuid}", "pgn": SCHOLARS_MATE, "time_control": "600",
         "end_time": end_time, "rated": True, "tcn": "mC0K", "uuid": uuid, "initial_setup": "", "fen": "x",
         "time_class": "rapid", "rules": rules, "eco": "https://www.chess.com/openings/Kings-Pawn-Opening",
         "white": {"rating": 1500, "result": result[0], "@id": "x", "username": white[0], "uuid": white[1]},
         "black": {"rating": 1450, "result": result[1], "@id": "y", "username": black[0], "uuid": black[1]}}
    if accuracies:
        g["accuracies"] = accuracies
    return g


def months():
    cur, prev = chesscom._recent_months()
    return cur, prev, "2025/01"


def ts(month, day=10, hour=0):
    y, m = map(int, month.split("/"))
    return int(dt.datetime(y, m, day, hour, tzinfo=dt.timezone.utc).timestamp())


# ---------------------------------------------------------------- normalize

@pytest.mark.parametrize("white,black,winner,term", [
    ("win", "checkmated", "white", "checkmate"),
    ("resigned", "win", "black", "resign"),
    ("win", "timeout", "white", "timeout"),
    ("abandoned", "win", "black", "abandoned"),
    ("win", "lose", "white", "other"),
    ("win", "kingofthehill", "white", "other"),
    ("agreed", "agreed", None, "agreed"),
    ("repetition", "repetition", None, "repetition"),
    ("stalemate", "stalemate", None, "stalemate"),
    ("insufficient", "insufficient", None, "insufficient"),
    ("50move", "50move", None, "50move"),
    ("timevsinsufficient", "timevsinsufficient", None, "timevsinsufficient"),
    ("weird", "weird", None, "other"),
])
def test_normalize_result_and_termination(white, black, winner, term):
    doc = chesscom.normalize_game(raw_game("g1", result=(white, black)))
    assert doc["result"] == {"winner": winner, "termination": term}


def test_normalize_fields():
    doc = chesscom.normalize_game(raw_game("g1", end_time=1_700_000_000, accuracies={"white": 91.5, "black": 80.1}))
    assert doc["_id"] == "chesscom:g1" and doc["platform"] == "chesscom"
    assert doc["white"] == {"player_id": "chesscom:ua", "username": "Alice", "rating": 1500, "result": "win"}
    assert doc["black"]["player_id"] == "chesscom:ub" and doc["black"]["result"] == "resigned"
    assert doc["end_time"] == dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=dt.timezone.utc)
    assert doc["chesscom_accuracies"] == {"white": 91.5, "black": 80.1}
    assert doc["rules"] == "chess" and doc["time_class"] == "rapid" and doc["rated"] is True
    assert chesscom.normalize_game(raw_game("g2"))["chesscom_accuracies"] is None


# ---------------------------------------------------------------- HTTP client

def test_session_headers():
    s = chesscom.session()
    assert s.headers["User-Agent"] == config.CHESSCOM_USER_AGENT and s.headers["Accept-Encoding"] == "gzip"


def test_retries_with_backoff_on_429_5xx_and_connection_errors(monkeypatch):
    seq = [FakeResp(429, headers={"Retry-After": "3"}), FakeResp(503), requests.ConnectionError("down"),
           FakeResp(200, {"username": "alice"})]
    sleeps = []

    class S:
        def get(self, url, headers=None, timeout=None):
            r = seq.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    monkeypatch.setattr(chesscom, "_session", S())
    monkeypatch.setattr(chesscom, "_sleep", sleeps.append)
    assert chesscom.fetch_profile("Alice") == {"username": "alice"}
    assert sleeps == [3.0, 2.0, 4.0]


def test_gives_up_after_max_retries(monkeypatch):
    class S:
        def get(self, url, headers=None, timeout=None):
            return FakeResp(429)

    monkeypatch.setattr(chesscom, "_session", S())
    monkeypatch.setattr(chesscom, "_sleep", lambda s: None)
    with pytest.raises(chesscom.ChessComError):
        chesscom.fetch_profile("alice")


def test_not_found(cc):
    with pytest.raises(chesscom.NotFound):
        chesscom.fetch_profile("nobody")
    assert chesscom.fetch_stats("nobody") == {}


def test_one_request_in_flight(monkeypatch):
    state = {"now": 0, "max": 0}
    guard = threading.Lock()

    class S:
        def get(self, url, headers=None, timeout=None):
            with guard:
                state["now"] += 1
                state["max"] = max(state["max"], state["now"])
            time.sleep(0.01)
            with guard:
                state["now"] -= 1
            return FakeResp(200, {})

    monkeypatch.setattr(chesscom, "_session", S())
    threads = [threading.Thread(target=chesscom.fetch_profile, args=("a",)) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert state["max"] == 1


def test_fetch_month_etag(cc):
    url = f"{BASE}/player/alice/games/2025/01"
    cc.add(url, {"games": [raw_game("g1")]}, etag='"e1"')
    games, etag = chesscom.fetch_month(url)
    assert len(games) == 1 and etag == '"e1"'
    assert chesscom.fetch_month(url, '"e1"') == (None, '"e1"')
    assert cc.calls[-1][1] == {"If-None-Match": '"e1"'}


# ---------------------------------------------------------------- sync

def test_sync_imports_games_and_player(cc, db):
    cur, prev, old = months()
    cc.player("Alice", {old: [raw_game("g1", end_time=ts(old))],
                        cur: [raw_game("g2", end_time=ts(cur, 1)), raw_game("g3", end_time=ts(cur, 1, 5))]})
    res = chesscom.sync_player(db, username="alice")
    assert res["player_id"] == "chesscom:ua" and res["games"] == 3 and res["new"] == 3
    p = db.players.find_one({"_id": "chesscom:ua"})
    assert p["username"] == "Alice" and p["username_lower"] == "alice" and p["country"] == "IN"
    assert p["ratings"]["blitz"] == {"last": 1500, "best": 1600}
    assert p["sync"]["status"] == "idle" and p["sync"]["imported"] == 3 and p["sync"]["games_total"] == 3
    assert p["sync"]["last_synced_at"] is not None and p["sync"]["last_error"] is None
    assert db.games.count_documents({}) == 3
    st = db.sync_state.find_one({"_id": f"chesscom:ua:{old.replace('/', '-')}"})
    assert st["complete"] is True and st["etag"] == f'"alice-{old}"' and st["month"] == old
    assert db.sync_state.find_one({"_id": f"chesscom:ua:{cur.replace('/', '-')}"})["complete"] is False
    # the newest month was fetched once (to learn the uuid) and reused by the walk
    assert cc.urls().count(f"{BASE}/player/alice/games/{cur}") == 1


def test_etag_304_skips_month_and_complete_past_months_not_refetched(cc, db):
    cur, prev, old = months()
    cc.player("Alice", {old: [raw_game("g1", end_time=ts(old))], prev: [raw_game("g2", end_time=ts(prev))],
                        cur: [raw_game("g3", end_time=ts(cur, 1))]})
    chesscom.sync_player(db, username="alice")
    db.games.delete_one({"_id": "chesscom:g2"})   # a 304 must not re-import anything
    cc.calls.clear()
    res = chesscom.sync_player(db, player_id="chesscom:ua")
    urls = cc.urls()
    assert f"{BASE}/player/alice/games/{old}" not in urls      # complete past month: no request at all
    revalidated = [h for u, h in cc.calls if u.endswith(prev) or u.endswith(cur)]
    assert len(revalidated) == 2 and all("If-None-Match" in h for h in revalidated)
    assert db.games.find_one({"_id": "chesscom:g2"}) is None   # prev month returned 304
    assert res["months_fetched"] == 0 and res["months_skipped"] == 3 and res["games"] == 3


def test_changed_recent_month_is_reimported(cc, db):
    cur, prev, old = months()
    urls = cc.player("Alice", {cur: [raw_game("g1", end_time=ts(cur, 1))]})
    chesscom.sync_player(db, username="alice")
    cc.add(urls[0], {"games": [raw_game("g1", end_time=ts(cur, 1)), raw_game("g2", end_time=ts(cur, 1, 3))]},
           etag='"v2"')
    assert chesscom.sync_player(db, player_id="chesscom:ua")["new"] == 1
    assert db.sync_state.find_one({"_id": f"chesscom:ua:{cur.replace('/', '-')}"})["etag"] == '"v2"'


def test_shared_game_stored_once_and_keeps_analysis_state(cc, db):
    cur, prev, old = months()
    shared = raw_game("shared", end_time=ts(old))
    cc.player("Alice", {old: [shared, raw_game("a2", black=("Carol", "uc"), end_time=ts(old, 12))]})
    cc.player("Bob", {old: [shared]}, chesscom_id=2)
    chesscom.sync_player(db, username="alice")
    state = {"status": "done", "version": config.ANALYSIS_VERSION, "at": dt.datetime.now(dt.timezone.utc)}
    db.games.update_one({"_id": "chesscom:shared"}, {"$set": {"analysis_state": state, "analysis": {"x": 1}}})
    res = chesscom.sync_player(db, username="bob")
    assert res["player_id"] == "chesscom:ub" and res["new"] == 0
    assert db.games.count_documents({"_id": "chesscom:shared"}) == 1
    g = db.games.find_one({"_id": "chesscom:shared"})
    assert g["analysis_state"]["status"] == "done" and g["analysis"] == {"x": 1}
    assert g["white"]["player_id"] == "chesscom:ua" and g["black"]["player_id"] == "chesscom:ub"
    assert db.players.count_documents({}) == 2


def test_accuracies_added_later_are_picked_up(cc, db):
    cur, prev, old = months()
    urls = cc.player("Alice", {cur: [raw_game("g1", end_time=ts(cur, 1))]})
    chesscom.sync_player(db, username="alice")
    cc.add(urls[0], {"games": [raw_game("g1", end_time=ts(cur, 1), accuracies={"white": 90, "black": 70})]},
           etag='"v2"')
    chesscom.sync_player(db, player_id="chesscom:ua")
    assert db.games.find_one({"_id": "chesscom:g1"})["chesscom_accuracies"] == {"white": 90, "black": 70}


def test_max_games_cap(cc, db):
    cur, prev, old = months()
    older = "2024/06"
    mk = lambda m, n: [raw_game(f"{m}-{i}", end_time=ts(m, 1, i)) for i in range(n)]
    cc.player("Alice", {cur: mk(cur, 5), old: mk(old, 5), older: mk(older, 5)})
    res = chesscom.sync_player(db, username="alice", max_games=7)
    assert res["games"] == 7 and db.games.count_documents({}) == 7
    assert f"{BASE}/player/alice/games/{older}" not in cc.urls()
    # the newest games of the partially taken month were kept
    assert {g["_id"] for g in db.games.find({"_id": {"$regex": old}})} == {f"chesscom:{old}-4", f"chesscom:{old}-3"}
    assert db.sync_state.find_one({"_id": f"chesscom:ua:{old.replace('/', '-')}"})["complete"] is False


def test_priority_marking(cc, db, monkeypatch):
    monkeypatch.setattr(config, "PRIORITY_RECENT_GAMES", 3)
    cur, prev, old = months()
    games = [raw_game(f"g{i}", end_time=ts(old, 1, i)) for i in range(5)]       # g4 newest
    cc.player("Alice", {old: games})
    chesscom.sync_player(db, username="alice")
    prio = {g["_id"]: g["analysis_priority"] for g in db.games.find()}
    assert prio == {"chesscom:g4": 2, "chesscom:g3": 2, "chesscom:g2": 2, "chesscom:g1": 1, "chesscom:g0": 1}
    # Bob's ranks: b1, b0, g1 (-> 2), g0 (-> 1). $max never lowers a priority.
    db.games.update_one({"_id": "chesscom:g1"}, {"$set": {"analysis_priority": 5}})
    cc.player("Bob", {old: games[:2], cur: [raw_game(f"b{i}", white=("Bob", "ub"), black=("Zed", "uz"),
                                                     end_time=ts(cur, 1, i)) for i in range(2)]}, chesscom_id=2)
    chesscom.sync_player(db, username="bob")
    prio = {g["_id"]: g["analysis_priority"] for g in db.games.find()}
    assert prio["chesscom:b1"] == 2 and prio["chesscom:b0"] == 2
    assert prio["chesscom:g1"] == 5 and prio["chesscom:g0"] == 1


def test_priority_rises_via_opponent(cc, db, monkeypatch):
    monkeypatch.setattr(config, "PRIORITY_RECENT_GAMES", 1)
    cur, prev, old = months()
    shared = raw_game("shared", end_time=ts(old, 1))
    cc.player("Alice", {old: [shared, raw_game("newer", black=("Carol", "uc"), end_time=ts(old, 2))]})
    chesscom.sync_player(db, username="alice")
    assert db.games.find_one({"_id": "chesscom:shared"})["analysis_priority"] == 1
    cc.player("Bob", {old: [shared]}, chesscom_id=2)
    chesscom.sync_player(db, username="bob")
    assert db.games.find_one({"_id": "chesscom:shared"})["analysis_priority"] == 2


def test_provisional_player_migrates_when_games_appear(cc, db):
    cc.player("Newbie", {})
    p = chesscom.ensure_player(db, "Newbie")
    assert p["_id"] == "chesscom:name:newbie"
    uid = db.users.insert_one({"linked_players": [p["_id"]], "primary_player": p["_id"]}).inserted_id
    assert chesscom.sync_player(db, player_id=p["_id"])["games"] == 0
    cur, prev, old = months()
    cc.player("Newbie", {cur: [raw_game("n1", white=("Newbie", "un"), end_time=ts(cur, 1))]})
    res = chesscom.sync_player(db, player_id="chesscom:name:newbie")
    assert res["player_id"] == "chesscom:un"
    u = db.users.find_one({"_id": uid})
    assert u["linked_players"] == ["chesscom:un"] and u["primary_player"] == "chesscom:un"
    assert db.players.find_one({"_id": "chesscom:name:newbie"}) is None


def test_sync_job_heartbeats_and_errors(cc, db):
    cur, prev, old = months()
    cc.player("Alice", {old: [raw_game("g1", end_time=ts(old))], cur: [raw_game("g2", end_time=ts(cur, 1))]})
    db.jobs.insert_one({"key": "sync:x", "type": "sync_player", "payload": {"username": "alice"},
                        "status": "running", "worker": "w1"})
    job = db.jobs.find_one({"key": "sync:x"})
    res = chesscom.sync_player_job(db, job, None)
    assert res["games"] == 2
    prog = db.jobs.find_one({"key": "sync:x"})["progress"]
    assert prog["months_done"] == 2 and prog["months_total"] == 2 and prog["games"] == 2

    cc.routes[f"{BASE}/player/alice/games/{cur}"] = lambda h: FakeResp(500)
    with pytest.raises(chesscom.ChessComError):
        chesscom.sync_player_job(db, {**job, "payload": {"player_id": "chesscom:ua"}}, None)
    s = db.players.find_one({"_id": "chesscom:ua"})["sync"]
    assert s["status"] == "error" and "500" in s["last_error"]


def test_history_choice_is_used_by_every_sync(cc, db):
    cur, prev, old = months()
    mk = lambda m, n: [raw_game(f"{m}-{i}", end_time=ts(m, 1, i)) for i in range(n)]
    cc.player("Alice", {cur: mk(cur, 5), old: mk(old, 5)})
    chesscom.ensure_player(db, "alice")
    chesscom.set_history_choice(db, "chesscom:ua", 3)
    res = chesscom.sync_player(db, player_id="chesscom:ua")
    assert res["games"] == 3 and res["max_games"] == 3 and db.games.count_documents({}) == 3
    # raising the choice imports the older games on the next sync
    chesscom.set_history_choice(db, "chesscom:ua", 8)
    assert chesscom.sync_player(db, player_id="chesscom:ua")["games"] == 8
    assert db.games.count_documents({}) == 8


def test_sync_job_picks_up_choice_raised_mid_run(cc, db, monkeypatch):
    cur, prev, old = months()
    mk = lambda m, n: [raw_game(f"{m}-{i}", end_time=ts(m, 1, i)) for i in range(n)]
    cc.player("Alice", {cur: mk(cur, 5), old: mk(old, 5)})
    chesscom.ensure_player(db, "alice")
    chesscom.set_history_choice(db, "chesscom:ua", 2)
    real = chesscom.sync_player
    calls = []

    def spy(*a, **k):
        r = real(*a, **k)
        calls.append(r["max_games"])
        if len(calls) == 1:
            chesscom.set_history_choice(db, "chesscom:ua", 6)   # user clicked "analyse more" meanwhile
        return r
    monkeypatch.setattr(chesscom, "sync_player", spy)
    job = {"_id": 1, "worker": "w", "payload": {"player_id": "chesscom:ua"}}
    db.jobs.insert_one({**job, "key": "sync:chesscom:ua"})
    res = chesscom.sync_player_job(db, job, None)
    assert calls == [2, 6] and res["games"] == 6


@pytest.mark.parametrize("value,expected", [(None, None), ("", None), (100, 100), ("250", 250), (10 ** 6, 2000)])
def test_parse_history_choice(value, expected, monkeypatch):
    monkeypatch.setattr(config, "HISTORY_MAX_GAMES", 2000)
    assert chesscom.parse_history_choice(value) == expected


@pytest.mark.parametrize("value", [0, -5, "abc", 12.5, True, [3]])
def test_parse_history_choice_rejects(value):
    with pytest.raises(ValueError):
        chesscom.parse_history_choice(value)
