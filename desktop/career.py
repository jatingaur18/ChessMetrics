"""Run the website's game analysis, mining, statistics and practice APIs locally."""
import datetime as dt
import io
import logging
import threading
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import chess.pgn
from bson import ObjectId
from flask import g, request

from backend import jobs, pipeline, workers
from backend.analysis.clocks import parse_time_control
from backend.api import games, practice, stats
from backend.api.auth import me_payload
from backend.api.common import JSONProvider
from backend.sync import chesscom
from . import library, online
from .documents import Documents

LOCAL_USER = ObjectId("000000000000000000000001")


def game_doc(row):
    headers = chess.pgn.read_headers(io.StringIO(row["pgn"])) or {}
    try:
        when = dt.datetime.strptime(headers.get("UTCDate",row["date"])+" "+headers.get("UTCTime","00:00:00"),
                                    "%Y.%m.%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        when = dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)
    control = headers.get("TimeControl","")
    base, inc = parse_time_control(control)
    duration = (base or 0)+40*(inc or 0)
    speed = ("daily" if "/" in control else "bullet" if 0<duration<180 else
             "blitz" if 0<duration<600 else "rapid" if duration else "unclassified")
    winner = {"1-0":"white","0-1":"black"}.get(row["result"])
    doc = dict(pgn=row["pgn"], rules="chess", time_class=speed, time_control=control, rated=None,
               end_time=when, url=headers.get("Link",""), result={"winner":winner,"termination":headers.get("Termination","other")},
               imported_at=dt.datetime.now(dt.timezone.utc), **pipeline.new_game_fields("chess"))
    for side in ("white","black"):
        doc[side]={"player_id":"library:"+row[side].casefold(),"username":row[side],"rating":row[side+"elo"]}
    return doc


class Career:
    def __init__(self, path):
        self.db = Documents(path)
        self.thread = None
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return
            pipeline.migrate_queue(self.db)
            self.thread=threading.Thread(target=self.run,daemon=True,name="career-analysis")
            self.thread.start()

    def run(self):
        ctx=workers.Context(self.db)
        worker="desktop-"+uuid4().hex
        try:
            while not self.stop.is_set():
                try:
                    if workers.run_once(self.db,ctx,worker):
                        continue
                except Exception:
                    logging.exception("Career worker paused after an error")
                self.stop.wait(2)
        finally:
            ctx.close()


def register(app, home, path, token):
    career = Career(home / "career.db")
    app.extensions["career"]=career
    app.json=JSONProvider(app)
    for module in (games, practice, stats):
        app.register_blueprint(module.bp)

    @app.before_request
    def prepare():
        if not request.path.startswith("/api/"):
            return
        import secrets
        from flask import abort
        if not secrets.compare_digest(request.headers.get("X-Workbench",""),token):
            abort(403)
        g.career_db=career.db
        g.user=career.db.users.find_one({"_id":LOCAL_USER})
        if g.user:
            career.start()

    @app.get("/api/me")
    def me():
        if not g.user:
            return {"error":"Select a player for career analysis"},401
        return me_payload(career.db,g.user)

    @app.post("/api/auth/logout")
    def change_player():
        return {"ok":True}

    @app.get("/api/desktop/players")
    def player_names():
        target=path(request.args["library"])
        if not target.is_file():
            raise ValueError("Unknown library")
        with closing(library.connect(target)) as db:
            return [row[0] for row in db.execute(
                "SELECT name FROM (SELECT white AS name FROM games UNION SELECT black FROM games) "
                "WHERE name NOT IN ('','?') ORDER BY name COLLATE NOCASE")]

    @app.route("/api/desktop/preferences",methods=["GET","POST"])
    def preferences():
        if request.method=="POST":
            data=request.json
            key=data["key"]
            if not isinstance(key,str) or not key.startswith("cm.") or len(key)>120:
                raise ValueError("Invalid preference")
            career.db.preferences.replace_one({"_id":key},{"_id":key,"value":data["value"]},upsert=True)
        return {item["_id"]:item["value"] for item in career.db.preferences.find()}

    @app.post("/api/desktop/connect")
    def connect_player():
        data=request.json
        name=data["player"].strip()
        source=data["source"]
        if not name or len(name)>200:
            raise ValueError("Enter a player name")
        db=career.db
        maximum=chesscom.parse_history_choice(data.get("limit")) or 100
        if source=="chesscom":
            import re
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}",name):
                raise ValueError("Invalid Chess.com username")
            try:
                player=chesscom.ensure_player(db,name)
            except chesscom.ChessComError as exc:
                raise ValueError(str(exc)) from exc
            pid=player["_id"]
            chesscom.set_history_choice(db,pid,maximum)
        elif source in ("library","lichess"):
            target=path(data["library"])
            if not target.is_file():
                raise ValueError("Unknown library")
            pid="library:"+name.casefold()
            with closing(library.connect(target)) as local:
                if source=="lichess":
                    online.scout(local,"lichess",name,maximum)
                rows=local.execute("SELECT * FROM games WHERE white=? OR black=? ORDER BY date DESC,id DESC LIMIT ?",
                                   (name,name,maximum))
                count=0
                for rank,row in enumerate(rows):
                    doc=game_doc(row)
                    db.games.update_one({"_id":"pgn:"+row["digest"]},
                                        {"$setOnInsert":doc, "$min":{"analysis_rank":rank}},upsert=True)
                    count+=1
                if not count:
                    raise ValueError("No games found for this player")
            db.players.update_one({"_id":pid},{"$set":{"username":name,"platform":source,"username_lower":name.casefold()}},upsert=True)
        else:
            raise ValueError("Select a game source")
        db.users.update_one({"_id":LOCAL_USER},{"$addToSet":{"linked_players":pid},"$set":{"primary_player":pid},
                            "$setOnInsert":{"created_at":dt.datetime.now(dt.timezone.utc),"settings":{"daily_new_cards":15}}},upsert=True)
        if source=="chesscom":
            jobs.enqueue(db,"sync_player","sync:"+pid,{"player_id":pid},priority=5)
        pipeline.enqueue_unmined_for_player(db,pid)
        career.start()
        return me_payload(db,db.users.find_one({"_id":LOCAL_USER}))
