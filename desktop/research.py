"""Local preparation jobs. A single engine worker shares cached evaluations."""
import threading
import io
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import chess
import chess.engine
import chess.pgn

from . import library
from .preparation import repertoire
from backend.analysis import divider, endgame, winpct

pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prep")
jobs = {}
lock = threading.Lock()


def starter(db, player, side):
    game = chess.pgn.Game()
    game.headers["Event"] = f"{player} · {side} repertoire"
    def visit(node, board, depth):
        if depth >= 16:
            return
        rows = library.search(db, {"exact_"+side: player, "fen": board.fen()}, True)
        own = board.turn == (side == "white")
        for row in rows[:1 if own else 3]:
            move = board.parse_uci(row["move"])
            child = node.add_variation(move)
            child.comment = f"{row['games']} games (+{row['white']} ={row['draws']} -{row['black']})"
            board.push(move)
            visit(child, board, depth+1)
            board.pop()
    visit(game, game.board(), 0)
    return library.chapter(game)


def paths(db, study, opponent):
    positions = repertoire(study)
    other = "black" if study["kind"] == "white" else "white"
    matches = []
    def walk(board, sans, ucis, weight, visited):
        key = library.position(board)
        entry = positions.get(key)
        if not entry or key in visited or len(sans) >= 24:
            matches.append(dict(line=" ".join(sans), moves=ucis, probability=weight, fen=board.fen(),
                                reason="Repertoire ends" if not entry else "Line complete"))
            return
        if entry["own"]:
            moves = [(entry["moves"][0], 1)]
        else:
            rows = library.search(db, {"exact_"+other:opponent, "fen":board.fen()}, True)
            total = sum(row["games"] for row in rows)
            moves = [(r["move"], r["games"]/total) for r in rows[:4]]
        if not moves:
            matches.append(dict(line=" ".join(sans), moves=ucis, probability=weight, fen=board.fen(),
                                reason="Opponent data ends"))
        for uci, freq in moves:
            if weight*freq < .01:
                continue
            move = board.parse_uci(uci)
            san = board.san(move)
            board.push(move)
            walk(board, sans+[san], ucis+[uci], weight*freq, visited | {key})
            board.pop()
    for fen in dict.fromkeys(c["nodes"][0]["fen"] for c in study["chapters"]):
        start = len(matches)
        walk(chess.Board(fen), [], [], 1, set())
        for item in matches[start:]:
            item["root"] = fen
    return sorted(matches, key=lambda item: -item["probability"])


def ensure_eval_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS scores(pos TEXT, engine TEXT, depth INTEGER, cp INTEGER, best TEXT,
        PRIMARY KEY(pos,engine,depth));
    CREATE TABLE IF NOT EXISTS mistakes(game INTEGER, ply INTEGER, player TEXT COLLATE NOCASE, fen TEXT,
        played TEXT, best TEXT, loss INTEGER, phase TEXT, eco TEXT, PRIMARY KEY(game,ply));
    CREATE TABLE IF NOT EXISTS quality(game INTEGER, ply INTEGER, player TEXT COLLATE NOCASE,
        accuracy REAL, loss INTEGER, phase TEXT, ending TEXT, clock REAL, PRIMARY KEY(game,ply));
    """)


def evaluate(db, engine, board, depth):
    fen = board.fen()
    name = engine.id.get("name", "Stockfish")
    row = db.execute("SELECT cp,best FROM scores WHERE pos=? AND engine=? AND depth>=? ORDER BY depth DESC LIMIT 1",
                     (fen,name,depth)).fetchone()
    if row:
        return row["cp"],row["best"]
    info = engine.analyse(board, chess.engine.Limit(depth=depth))
    cp = info["score"].white().score(mate_score=10000)
    pv = info.get("pv", [])
    best = pv[0].uci() if pv else ""
    db.execute("INSERT OR REPLACE INTO scores VALUES(?,?,?,?,?)",(fen,name,depth,cp,best))
    return cp,best


def start_job(path, executable, data):
    key = uuid4().hex
    with lock:
        jobs[key] = dict(state="Queued", completed=0, total=0, result=[])
    def update(**values):
        with lock:
            jobs[key].update(values)
    def run():
        db = library.connect(path)
        try:
            ensure_eval_schema(db)
            update(state="Analysing")
            with chess.engine.SimpleEngine.popen_uci(executable) as engine:
                if data["mode"] == "health":
                    study = library.load_study(db, data["study"])
                    fens = {n["fen"] for c in study["chapters"] for n in c["nodes"]}
                    update(total=len(fens))
                    flags=[]
                    for i, fen in enumerate(fens,1):
                        score,_ = evaluate(db,engine,chess.Board(fen),14)
                        if score * (1 if study["kind"]=="white" else -1) < -75:
                            flags.append(dict(fen=fen,score=score))
                        db.commit()
                        update(completed=i)
                    update(result=flags)
                else:
                    player = data["player"]
                    games = db.execute("SELECT id,white,black,eco,pgn FROM games WHERE white=? OR black=? "
                                       "ORDER BY date DESC,id DESC LIMIT ?", (player,player,max(1,min(1000,int(data.get("limit",200)))))).fetchall()
                    update(total=len(games))
                    for i,game in enumerate(games,1):
                        record=chess.pgn.read_game(io.StringIO(game["pgn"]))
                        nodes=list(record.mainline())
                        board=record.board()
                        boards=[board.copy(stack=False)]
                        for node in nodes:
                            board.push(node.move)
                            boards.append(board.copy(stack=False))
                        middle,end=divider.divide(boards)
                        for ply,node in enumerate(nodes):
                            board=boards[ply]
                            side="white" if board.turn else "black"
                            if game[side].casefold()!=player.casefold():
                                continue
                            before,best=evaluate(db,engine,board,10)
                            phase=divider.phase_of(ply,middle,end)
                            after,_=evaluate(db,engine,boards[ply+1],10)
                            loss=(before-after)*(1 if side=="white" else -1)
                            acc=winpct.move_accuracy(winpct.pov_win(before,board.turn),winpct.pov_win(after,board.turn))
                            db.execute("INSERT OR REPLACE INTO quality VALUES(?,?,?,?,?,?,?,?)",
                                       (game["id"],ply,player,acc,max(0,loss),phase,
                                        endgame.endgame_type(board) if phase=="endgame" else "",node.clock()))
                            if best and loss>=100:
                                db.execute("INSERT OR REPLACE INTO mistakes VALUES(?,?,?,?,?,?,?,?,?)",
                                           (game["id"],ply,player,board.fen(),node.move.uci(),best,loss,phase,game["eco"]))
                        db.commit()
                        update(completed=i)
            update(state="Complete")
        except Exception as exc:
            update(state="Failed",error=str(exc))
        finally:
            db.close()
    pool.submit(run)
    return dict(job=key)


def weaknesses(db, player, study=None):
    ensure_eval_schema(db)
    rows = [dict(r) for r in db.execute("SELECT * FROM mistakes WHERE player=? ORDER BY loss DESC",(player,))]
    metrics = db.execute("""SELECT phase,ending,CASE WHEN clock IS NULL THEN 'No clock'
        WHEN clock<120 THEN 'Under 2 min' ELSE '2 min or more' END AS time_band,
        count(*) AS moves,round(avg(accuracy),1) AS accuracy FROM quality
        WHERE player=? GROUP BY phase,ending,time_band ORDER BY moves DESC""",(player,))
    keys = repertoire(study) if study else None
    puzzles = [row for row in rows if keys is None or library.position(chess.Board(row["fen"])) in keys][:500]
    for row in puzzles:
        after=chess.Board(row["fen"])
        after.push_uci(row["played"])
        reply=db.execute("SELECT best FROM scores WHERE pos=? AND best!='' ORDER BY depth DESC LIMIT 1",
                         (after.fen(),)).fetchone()
        if reply:
            row["punish"]={"fen":after.fen(),"answer":reply[0]}
    return dict(phases=dict(Counter(r["phase"] for r in rows)), puzzles=puzzles,
                metrics=[dict(r) for r in metrics])
