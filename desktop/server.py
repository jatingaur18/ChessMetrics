"""Serve the offline workstation on an authenticated, ephemeral loopback port."""
import argparse
import csv
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from collections import deque
from pathlib import Path

import chess
import chess.engine
import chess.pgn
import requests
from flask import Flask, abort, g, jsonify, request
from werkzeug.serving import make_server

from . import library, online, preparation, research

ROOT = Path(__file__).resolve().parents[1]


def engine_path(name="Stockfish"):
    if name == "Stockfish":
        matches = sorted((ROOT / "engines").rglob("stockfish*.exe"))
        if matches:
            return str(matches[0])
    elif name == "Secondary" and os.environ.get("CHESSMETRICS_SECOND_ENGINE"):
        return os.environ["CHESSMETRICS_SECOND_ENGINE"]
    raise ValueError(f"{name} engine is unavailable")


class Analyses:
    def __init__(self):
        self.active = {}
        self.latest = {}
        self.stopped = deque(maxlen=512)
        self.lock = threading.Lock()

    def stop(self, key):
        with self.lock:
            self.stopped.append(key)
            engine = self.active.pop(key, None)
        if engine:
            engine.close()

    def run(self, data):
        board = chess.Board(data["fen"])
        if data.get("threat"):
            if board.is_check():
                raise ValueError("Threat view is unavailable in check")
            board.push(chess.Move.null())
        key = data["job"]
        engine = chess.engine.SimpleEngine.popen_uci(engine_path(data.get("engine", "Stockfish")),
                                                      timeout=20)
        with self.lock:
            if key in self.stopped:
                engine.close()
                return dict(fen=board.fen(), lines=[])
            self.active[key] = engine
        try:
            depth = max(1, min(40, int(data.get("depth", 16))))
            if "strength" in data and "Skill Level" in engine.options:
                engine.configure({"Skill Level":max(0,min(20,int(data["strength"])))})
            limit = None if data.get("infinite") else chess.engine.Limit(
                depth=depth, time=max(.1,min(120, data.get("seconds", 15))))
            result = dict(fen=board.fen(), lines=[])
            with engine.analysis(board, limit, multipv=max(1, min(8, int(data.get("lines", 3))))) as analysis:
                for info in analysis:
                    if "pv" not in info:
                        continue
                    result = dict(fen=board.fen(), lines=[
                        dict(pv=[m.uci() for m in line["pv"]], score=str(line["score"].white()),
                             evaluation=({"mate":line["score"].white().mate()} if line["score"].is_mate()
                                         else {"cp":line["score"].white().score()}),
                             depth=line.get("depth",0))
                        for line in analysis.multipv if "score" in line and line.get("pv")])
                    with self.lock:
                        self.latest[key] = result
            return result
        finally:
            with self.lock:
                self.active.pop(key, None)
                self.latest.pop(key, None)
            engine.close()


def create_app(home, token, assets=None):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    def path(name):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,60}", name):
            raise ValueError("Use letters, numbers, spaces, underscores or hyphens for the database name")
        if name.split(".")[0].upper() in {"CON", "PRN", "NUL", "AUX", *(f"{p}{i}" for p in ("COM","LPT") for i in range(1,10))}:
            raise ValueError("Reserved database name")
        return home / (name + ".sqlite3")
    library.initialize(path("My games"))
    app = Flask(__name__, static_folder=str(assets or ROOT / "client/dist-desktop"), static_url_path="")
    engines = Analyses()

    @app.before_request
    def authenticate():
        if request.path.startswith("/local/"):
            if not secrets.compare_digest(request.headers.get("X-Workbench", ""), token):
                abort(403)
            if request.view_args and "name" in request.view_args:
                target = path(request.view_args["name"])
                if not target.is_file():
                    abort(404)
                g.db = library.connect(target)
                if g.db.execute("PRAGMA user_version").fetchone()[0] != 3:
                    library.initialize(target)

    @app.teardown_request
    def close(_error):
        if "db" in g:
            g.db.close()

    @app.errorhandler(ValueError)
    @app.errorhandler(KeyError)
    @app.errorhandler(requests.RequestException)
    @app.errorhandler(chess.engine.EngineError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    from .career import register
    register(app, home, path, token)

    @app.route("/local/libraries", methods=["GET", "POST"])
    def libraries():
        if request.method == "POST":
            library.initialize(path(request.json["name"].strip()))
        return sorted(p.stem for p in home.glob("*.sqlite3"))

    @app.post("/local/<name>/import")
    def import_file(name):
        stream = library.pgn_text(request.files["file"].stream)
        if request.form.get("mode") == "study":
            return jsonify(library.parse_chapters(stream))
        return library.import_games(g.db, stream)

    @app.get("/local/<name>/games")
    def games(name):
        return library.search(g.db, request.args)

    @app.get("/local/<name>/reference")
    def explorer(name):
        return library.search(g.db, request.args, reference=True)

    @app.get("/local/<name>/games/<int:game_id>")
    def game(name, game_id):
        row = g.db.execute("SELECT pgn FROM games WHERE id=?", (game_id,)).fetchone()
        if not row:
            abort(404)
        return library.chapter(chess.pgn.read_game(io.StringIO(row[0])))

    @app.route("/local/<name>/studies", methods=["GET", "POST"])
    def studies(name):
        if request.method == "POST":
            return library.save_study(g.db, request.json)
        return [dict(r) for r in g.db.execute("SELECT id,title,kind,tags,folder FROM studies ORDER BY title")]

    @app.get("/local/<name>/studies/<int:study_id>")
    def study(name, study_id):
        return library.load_study(g.db, study_id)

    @app.post("/local/<name>/export")
    def export(name):
        return jsonify(pgn="\n\n".join(str(library.game_from_chapter(c)) for c in request.json["chapters"]) + "\n")

    @app.post("/local/<name>/lichess-study")
    def lichess_study(name):
        data = request.json
        if "chapters" in data:
            pgn = "\n\n".join(str(library.game_from_chapter(c)) for c in data["chapters"])
            return online.study_exchange(data["study"], pgn)
        return jsonify(library.parse_chapters(online.study_exchange(data["study"])))

    @app.route("/local/<name>/twic", methods=["GET","POST"])
    def twic(name):
        if request.method == "POST":
            if "weekly" in request.json:
                g.db.execute("INSERT INTO cache VALUES('twic-weekly',?,0) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                             (str(int(bool(request.json["weekly"]))),))
                g.db.commit()
            else:
                result = online.update_twic(g.db)
                g.db.execute("UPDATE cache SET expires=? WHERE key='twic-weekly'",(time.time()+7*86400,))
                g.db.commit()
                return result
        row = g.db.execute("SELECT value,expires FROM cache WHERE key='twic-weekly'").fetchone()
        return dict(weekly=bool(row and row["value"]=="1"), due=bool(row and row["expires"]<=time.time()))

    @app.route("/local/<name>/notes", methods=["GET","POST"])
    def notes(name):
        args = request.json if request.method == "POST" else request.args
        key = library.position(chess.Board(args["fen"]))
        if request.method == "POST":
            g.db.execute("INSERT OR REPLACE INTO notes VALUES(?,?)", (key, args["body"]))
            g.db.commit()
        row = g.db.execute("SELECT body FROM notes WHERE position=?", (key,)).fetchone()
        return dict(body=row[0] if row else "")

    @app.post("/local/<name>/scout")
    def scout(name):
        data = request.json
        return online.scout(g.db, data["provider"], data["player"], data.get("limit", 200))

    @app.get("/local/<name>/dossier")
    def dossier(name):
        return jsonify(preparation.dossier(g.db, request.args["player"]))

    @app.post("/local/<name>/profile")
    def profile(name):
        fide=request.json["fide"].strip()
        if not fide.isdecimal():
            raise ValueError("Enter a numeric FIDE ID")
        g.db.execute("INSERT OR REPLACE INTO profiles VALUES(?,?)",(request.json["player"],fide))
        g.db.commit()
        return {"fide":fide}

    @app.route("/local/<name>/puzzles",methods=["GET","POST"])
    def puzzles(name):
        if request.method=="GET":
            return [dict(r) for r in g.db.execute("SELECT id,fen,answer,rating,opening FROM puzzles "
                "WHERE instr(lower(opening),lower(?))>0 ORDER BY rating LIMIT 40",(request.args.get("opening",""),))]
        reader=csv.DictReader(library.pgn_text(request.files["file"].stream))
        if not {"PuzzleId","FEN","Moves","Rating","OpeningTags"}.issubset(reader.fieldnames or []):
            raise ValueError("Choose a Lichess puzzle CSV with opening tags")
        total=0
        for row in reader:
            moves=row["Moves"].split()
            if len(moves)<2:
                continue
            board=chess.Board(row["FEN"])
            board.push_uci(moves[0])
            board.parse_uci(moves[1])
            cur=g.db.execute("INSERT OR IGNORE INTO puzzles VALUES(?,?,?,?,?,?)",(row["PuzzleId"],board.fen(),
                             moves[1],int(row["Rating"]),row.get("Themes",""),row["OpeningTags"]))
            total+=cur.rowcount
        g.db.commit()
        return {"imported":total}

    @app.route("/local/<name>/studies/<int:study_id>/practice", methods=["GET","POST"])
    def practice(name, study_id):
        study = library.load_study(g.db, study_id)
        if request.method == "POST":
            return preparation.grade(g.db, study, request.json["fen"], request.json["move"])
        keys = None
        if opponent := request.args.get("opponent"):
            keys = set()
            for path in research.paths(g.db, study, opponent):
                board = chess.Board(path["root"])
                keys.add(library.position(board))
                for move in path["moves"]:
                    board.push_uci(move)
                    keys.add(library.position(board))
        return jsonify(preparation.next_card(g.db, study, request.args.get("deadline"), keys))

    @app.get("/local/<name>/studies/<int:study_id>/report")
    def report(name, study_id):
        study = library.load_study(g.db, study_id)
        opponent = request.args.get("opponent","")
        return {**preparation.report(g.db, study, opponent), "paths": research.paths(g.db, study, opponent)}

    @app.get("/local/<name>/starter")
    def starter(name):
        side = request.args["side"]
        if side not in ("white", "black") or not request.args.get("player"):
            raise ValueError("Choose a player and colour")
        return research.starter(g.db, request.args["player"], side)

    @app.post("/local/<name>/jobs")
    def new_job(name):
        return research.start_job(path(name), engine_path(), request.json)

    @app.get("/local/<name>/jobs/<job>")
    def job_state(name, job):
        with research.lock:
            return dict(research.jobs[job])

    @app.get("/local/<name>/weaknesses")
    def weaknesses(name):
        study = library.load_study(g.db, request.args["study"]) if request.args.get("study") else None
        return research.weaknesses(g.db, request.args["player"], study)

    @app.get("/local/<name>/online")
    def reference(name):
        return online.lookup(g.db, request.args["source"], request.args["fen"])

    @app.post("/local/<name>/entrants")
    def entrants(name):
        return online.entrants(request.json["url"])

    @app.post("/local/<name>/novelty")
    def novelty(name):
        data=request.json
        board=chess.Board(data["fen"])
        for ply,uci in enumerate(data["moves"],1):
            if data.get("source") in ("masters","lichess"):
                moves={r["uci"] for r in online.lookup(g.db,data["source"],board.fen())["moves"]}
            else:
                moves={r["move"] for r in library.search(g.db,{**data.get("filters",{}),"fen":board.fen(),"match":"position","move":""},True)}
            if uci not in moves:
                return dict(ply=ply,move=board.san(board.parse_uci(uci)))
            board.push_uci(uci)
        return dict(ply=None)

    @app.post("/local/<name>/engine")
    def engine(name):
        if request.json.get("stop"):
            engines.stop(request.json["job"])
            return dict(stopped=True)
        return engines.run(request.json)

    @app.get("/local/<name>/engine/<job>")
    def live_engine(name, job):
        with engines.lock:
            return jsonify(engines.latest.get(job))

    @app.post("/local/<name>/prediction")
    def prediction(name):
        data=request.json
        board=chess.Board(data["fen"])
        side="white" if board.turn else "black"
        weights=Path(os.environ.get("CHESSMETRICS_MAIA_DIR",""))
        models=[]
        if os.environ.get("CHESSMETRICS_MAIA_DIR"):
            for file in weights.glob("*.pb.gz"):
                rating=re.search(r"(?<!\d)(1[1-9]00)(?!\d)",file.name)
                if rating:
                    models.append((int(rating[1]),file))
        if not models:
            raise ValueError("Configure CHESSMETRICS_MAIA_DIR with rating-labelled Maia weights")
        rating,model=min(models,key=lambda m:abs(m[0]-int(data["rating"])))
        rows=library.search(g.db,{"fen":board.fen(),"exact_"+side:data["player"]},True)
        total=sum(r["games"] for r in rows)
        with chess.engine.SimpleEngine.popen_uci([engine_path("Secondary"),"--weights="+str(model)]) as engine:
            move=engine.play(board,chess.engine.Limit(nodes=1)).move
        scores={r["move"]:0.8*r["games"]/total for r in rows}
        if move:
            scores[move.uci()]=scores.get(move.uci(),0)+(0.2 if total else 1)
        return dict(rating=rating,moves=[dict(uci=u,san=board.san(board.parse_uci(u)),weight=w)
                     for u,w in sorted(scores.items(),key=lambda item:-item[1])])

    @app.route("/local/<name>/events", methods=["GET","POST"])
    def events(name):
        if request.method == "POST":
            data = request.json
            g.db.execute("INSERT INTO events(title,date,players) VALUES(?,?,?)",
                         (data["title"], data["date"], json.dumps(data["players"])))
            g.db.commit()
        return [{**dict(row), "players": json.loads(row["players"])} for row in g.db.execute("SELECT * FROM events ORDER BY date")]
    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true", help="Print URL and exit when shell closes stdin")
    parser.add_argument("--home", default=str(Path(os.getenv("LOCALAPPDATA", Path.home())) / "ChessMetrics/Libraries"))
    args = parser.parse_args()
    token = secrets.token_urlsafe(32)
    app = create_app(args.home, token)
    career=app.extensions["career"]
    if career.db.users.find_one({}):
        career.start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}/#{token}"
    if args.stdio:
        print(url, flush=True)
        def watch_parent():
            sys.stdin.buffer.read()
            server.shutdown()
        threading.Thread(target=watch_parent, daemon=True).start()
    else:
        webbrowser.open(url)
    try:
        server.serve_forever()
    finally:
        career.stop.set()


if __name__ == "__main__":
    main()
