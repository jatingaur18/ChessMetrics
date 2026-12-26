import io
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.pgn
import pytest

from desktop import library
from desktop.server import create_app

PGN = """[Event "League"]
[White "Iris"]
[Black "Lin"]
[Result "1-0"]
[ECO "A06"]

1. Nf3 d5 2. g3 Nf6 3. Bg2 1-0

[Event "Open"]
[White "Iris"]
[Black "Kim"]
[Result "1/2-1/2"]

1. g3 d5 2. Nf3 Nf6 3. Bg2 1/2-1/2

[Event "Repeat"]
[White "Tom"]
[Black "Lin"]
[Result "0-1"]

1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 d5 0-1
"""
ANNOTATED = """[Event "Branches"]
[SetUp "1"]
[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 12"]
[Result "*"]

{First chapter} 12... c5 $1 {Idea [%cal Gc7c5] [%csl Rd4]} (12... d5 13. Nf3 (13. g3)) 13. e4 *

[Event "Another"]
[Result "*"]

1. d4 $5 *
"""


@pytest.fixture
def api(tmp_path):
    client = create_app(tmp_path, "test-token").test_client()
    client.environ_base["HTTP_X_WORKBENCH"] = "test-token"
    return client


BASE = "/local/My games/"


def upload(client, pgn, mode="games"):
    return client.post(BASE+"import",data={"file":(io.BytesIO(pgn.encode()),"test.pgn"),"mode":mode})


def test_reference_and_retry(api):
    assert upload(api,PGN).json["imported"] == 3
    assert upload(api,PGN).json["duplicates"] == 3
    root = api.get(BASE+"reference",query_string={"fen":chess.STARTING_FEN}).json
    assert next(r for r in root if r["move"]=="g1f3")["games"] == 2
    board=chess.Board()
    for move in ("Nf3","d5","g3","Nf6"):
        board.push_san(move)
    rows=api.get(BASE+"reference",query_string={"fen":board.fen()}).json
    assert rows == [dict(move="f1g2",games=2,white=1,draws=1,black=0)]
    rows=api.get(BASE+"games",query_string={"fen":board.fen(),"black":"lin","move":"f1g2"}).json
    assert len(rows)==1 and rows[0]["ply"]==4
    board.castling_rights=0
    assert not api.get(BASE+"games",query_string={"fen":board.fen()}).json


def test_study_roundtrip_and_concurrent_save(api):
    chapters=upload(api,ANNOTATED,"study").json
    saved=api.post(BASE+"studies",json={"title":"Prep","chapters":chapters}).json
    result=api.post(BASE+"export",json=saved).json["pgn"]
    reloaded=upload(api,result,"study").json
    assert reloaded == chapters
    assert len(reloaded)==2 and len(reloaded[0]["nodes"])==6
    assert api.post(BASE+"studies",json=saved).status_code==200
    assert api.post(BASE+"studies",json=saved).status_code==400


def test_prepare_and_recall(api,tmp_path):
    upload(api,PGN)
    chapters=upload(api,'[Event "White rep"]\n\n1. Nf3 d5 2. g3 *',"study").json
    saved=api.post(BASE+"studies",json={"title":"White","kind":"white","chapters":chapters}).json
    url=BASE+"studies/"+str(saved["id"])
    report=api.get(url+"/report?opponent=Lin").json
    assert any(r["move"]=="g8f6" for r in report["holes"])
    assert report["paths"]
    card=api.get(url+"/practice").json
    assert card["answer"]=="g1f3"
    assert api.post(url+"/practice",json={"fen":card["fen"],"move":"g1f3"}).json["correct"]
    db=library.connect(tmp_path/"My games.sqlite3")
    assert db.execute("select count(*) from cards").fetchone()[0]==1
    db.close()
    starter=api.get(BASE+"starter?player=Iris&side=white").json
    assert len(starter["nodes"])>2
    assert api.get(BASE+"dossier?player=Lin").json["black"]


def test_import_isolation_and_concurrency(tmp_path):
    app=create_app(tmp_path,"token")
    assert app.test_client().get("/local/libraries").status_code==403
    def run(_):
        c=app.test_client()
        c.environ_base["HTTP_X_WORKBENCH"]="token"
        return upload(c,PGN).json["imported"]
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(run,range(2)))==3
    db=library.connect(tmp_path/"My games.sqlite3")
    assert db.execute("select count(*) from games").fetchone()[0]==3
    db.close()


def test_ep_identity():
    board=chess.Board()
    board.push_san("e4")
    assert library.position(board).endswith("-")
    for move in ("a6","e5","d5"):
        board.push_san(move)
    assert library.position(board).endswith("d6")


def test_import_resume_after_committed_batch(tmp_path):
    path = tmp_path / "resume.sqlite3"
    library.initialize(path)
    text = "\n\n".join(f'[Event "Round {n}"]\n\n1. e4 *' for n in range(36))
    class Interrupted(io.StringIO):
        def readline(self, *args):
            line = super().readline(*args)
            if 'Round 34' in line:
                raise OSError("Test interruption")
            return line
    db = library.connect(path)
    with pytest.raises(OSError):
        library.import_games(db, Interrupted(text))
    db.close()
    db = library.connect(path)
    result = library.import_games(db, io.StringIO(text))
    assert result["imported"] == 4 and result["duplicates"] == 32
    assert db.execute("SELECT count(*) FROM positions").fetchone()[0] == 72
    db.close()


def test_tournament_identity_and_csv_drill(api):
    text = '[White "Müller"]\n[Black "Lin"]\n[WhiteFideId "345"]\n\n1. e4 *'
    result = api.post(BASE+"import",data={"file":(io.BytesIO(text.encode("cp1252")),"league.pgn")})
    assert result.json["imported"] == 1
    api.post(BASE+"profile",json={"player":"online-alias","fide":"345"})
    assert api.get(BASE+"dossier?player=online-alias").json["white"][0]["games"] == 1
    assert api.get(BASE+"games?fide=345").json[0]["white"] == "Müller"
    raw = f'PuzzleId,FEN,Moves,Rating,OpeningTags\nA,{chess.STARTING_FEN},e2e4 c7c5,1400,Sicilian\n'
    assert api.post(BASE+"puzzles",data={"file":(io.BytesIO(raw.encode()),"p.csv")}).json["imported"] == 1
    assert api.get(BASE+"puzzles?opening=sicilian").json[0]["answer"] == "c7c5"


def test_filling_coverage_gap_survives_restart(api, tmp_path):
    upload(api, PGN)
    data = {"title":"Switchback", "kind":"white",
            "chapters":upload(api,'[Event "A"]\n\n1. Nf3 d5 2. g3 *',"study").json}
    saved = api.post(BASE+"studies",json=data).json
    url=BASE+"studies/"+str(saved["id"])
    before=api.get(url+"/report?opponent=Lin").json["holes"]
    assert any(r["san"]=="Nf6" and r["fen"].split()[1]=="b" for r in before)
    saved["chapters"]=upload(api,'[Event "A"]\n\n1. Nf3 d5 (1... Nf6 2. g3) 2. g3 Nf6 3. Bg2 *',"study").json
    assert api.post(BASE+"studies",json=saved).status_code==200
    reopened=create_app(tmp_path,"again").test_client()
    reopened.environ_base["HTTP_X_WORKBENCH"]="again"
    after=reopened.get(url+"/report?opponent=Lin").json["holes"]
    assert len(after)<len(before)
