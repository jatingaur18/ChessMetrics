import io
from concurrent.futures import ThreadPoolExecutor

from backend import jobs, workers
from backend.tests.fakes import FakeEvaluator
from desktop.documents import Documents
from desktop.server import create_app


GAME = b'[Event "League"]\n[Date "2023.01.01"]\n[White "Alice"]\n[Black "Ben"]\n[Result "1-0"]\n[TimeControl "600"]\n\n1. e4 e5 2. Nf3 Nc6 1-0'


def test_desktop_career_contract_and_restart(tmp_path,monkeypatch):
    app=create_app(tmp_path,"key")
    career=app.extensions["career"]
    monkeypatch.setattr(career,"start",lambda:None)
    client=app.test_client()
    assert client.get("/api/games").status_code==403
    client.environ_base["HTTP_X_WORKBENCH"]="key"
    assert client.get("/api/me").status_code==401
    assert client.post("/local/My games/import",data={"file":(io.BytesIO(GAME),"league.pgn")}).json["imported"]==1
    assert client.get("/api/desktop/players?library=My%20games").json==["Alice","Ben"]
    data={"library":"My games","source":"library","player":"Alice","limit":100}
    assert client.post("/api/desktop/connect",json=data).json["primary_player"]=="library:alice"
    assert client.post("/api/desktop/connect",json=data).status_code==200
    assert career.db.games.count_documents({})==1
    ctx=workers.Context(career.db,factory=FakeEvaluator)
    for _ in range(10):
        if not workers.run_once(career.db,ctx,"test"):
            break
    game=career.db.games.find_one({})
    assert game["analysis_state"]["status"]=="done",game["analysis_state"]
    assert career.db.game_moves.find_one({"_id":game["_id"]})["moves"]
    for path in ("stats/overview","stats/openings","stats/phases","stats/time","stats/tactics",
                 "stats/endgames","weaknesses","plan","games","mistakes","sync/status","practice/stats","practice/next"):
        response=client.get("/api/"+path)
        assert response.status_code==200,(path,response.json)
    assert client.get("/api/stats/overview").json["games_analysed"]==1
    restarted=create_app(tmp_path,"again")
    monkeypatch.setattr(restarted.extensions["career"],"start",lambda:None)
    session=restarted.test_client()
    session.environ_base["HTTP_X_WORKBENCH"]="again"
    assert session.get("/api/me").json["primary_player"]=="library:alice"
    assert session.get("/api/stats/overview").json["games_analysed"]==1


def test_atomic_job_claim_across_connections(tmp_path):
    path=tmp_path/"docs.sqlite"
    jobs.enqueue(Documents(path),"stats_player","stats:test",{"player_id":"test"})
    with ThreadPoolExecutor(2) as pool:
        claims=list(pool.map(lambda i:jobs.claim(Documents(path),str(i)),range(2)))
    assert sum(c is not None for c in claims)==1
