"""Build `mistakes` for one colour of an analysed game (PLAN.md §6.1, CONTRACTS.md).

Job `mine_game`, payload {game_id, color}. Only that colour's moves are read, so
mining one player's side never touches the opponent's mistakes. Re-running is
idempotent: mistakes are upserted by "<game_id>:<ply>".
"""
import datetime as dt

import chess

from .. import config, jobs
from ..analysis.endgame import endgame_type
from . import motifs as motif_tagger
from .puzzles import ACCEPT_MULTIPV, accept_set, find_line

JUDGED = ("inaccuracy", "mistake", "blunder")
# Pass-2 (deep, ~1.5M-node MultiPV) searches cost about as much as analysing the whole
# game, so only mistakes and blunders get them; inaccuracies become "retry" exercises
# from pass-1 data (best move known, no forcing line / motif search).
DEEP_JUDGEMENTS = ("mistake", "blunder")
MAX_DEEP_PER_GAME = 12   # pass-2 searches per game-colour, worst loss first


def mine_game_job(db, job, ctx):
    p = job["payload"]
    return mine_game(db, p["game_id"], p["color"], ctx.evaluator)


def _capture_square(row):
    """Destination square of `row`'s move if it was a capture (to recognise recaptures)."""
    if row and row.get("is_capture"):
        return chess.Move.from_uci(row["uci"]).to_square
    return None


def classify(row, prev_row, evaluator, nodes, accept_nodes=None):
    """(kind, motifs, exercise) for one bad move, using pass-2 searches.

    The first search (MultiPV ACCEPT_MULTIPV at accept_nodes) gives both the accept
    set and the top-2 lines find_line needs; the line extension searches use `nodes`.
    """
    board = chess.Board(row["fen_before"])
    mover, played = board.turn, row["uci"]
    lines = evaluator.evaluate(board, accept_nodes or nodes, ACCEPT_MULTIPV)
    missed = find_line(board, evaluator, nodes, first_lines=lines[:2])
    if missed and missed["line"][0] != played:
        tags = motif_tagger.tag(board, missed["line"], _capture_square(prev_row))
        return "missed_tactic", tags, {"mode": "unique", "start_fen": row["fen_before"],
                                       "solution": missed["line"], "accept": []}
    kind, tags = "positional", motif_tagger.endgame_tags(board)
    after = board.copy(stack=False)
    after.push_uci(played)
    if not after.is_game_over():
        refutation = find_line(after, evaluator, nodes)
        if refutation:
            kind = "allowed_tactic"
            tags = motif_tagger.tag(after, refutation["line"], _capture_square(row))
    accept = accept_set(lines, mover, played) or ([row["best_uci"]] if row.get("best_uci") else [])
    return kind, tags, {"mode": "retry", "start_fen": row["fen_before"], "solution": [], "accept": accept}


def _shallow(row):
    """Retry exercise from pass-1 data only (over the per-game budget)."""
    board = chess.Board(row["fen_before"])
    accept = [row["best_uci"]] if row.get("best_uci") else []
    return "positional", motif_tagger.endgame_tags(board), {
        "mode": "retry", "start_fen": row["fen_before"], "solution": [], "accept": accept}


def mine_game(db, game_id, color, evaluator, nodes=None, max_deep=MAX_DEEP_PER_GAME, accept_nodes=None):
    if nodes is None:
        nodes, accept_nodes = config.PASS2_NODES, accept_nodes or config.ACCEPT_NODES
    else:   # explicit budget (tests, tools): keep the same 2/3 ratio unless told otherwise
        accept_nodes = accept_nodes or max(1, nodes * 2 // 3)
    game = db.games.find_one({"_id": game_id})
    gm = db.game_moves.find_one({"_id": game_id})
    if game is None or gm is None:
        raise LookupError(f"{game_id} is not analysed")
    pid = (game.get(color) or {}).get("player_id")
    rows = gm["moves"]
    by_ply = {r["ply"]: r for r in rows}
    index = {r["ply"]: i for i, r in enumerate(rows)}
    bad = sorted((r for r in rows if r["color"] == color and r.get("judgement") in JUDGED),
                 key=lambda r: (-r["loss"], r["ply"]))
    summary = game.get("analysis") or {}
    opening_family = (summary.get("opening") or {}).get("family")
    now = dt.datetime.now(dt.timezone.utc)
    ids, n_unique, motif_updates = [], 0, {}
    n_deep = 0

    for r in bad:
        deep = r.get("judgement") in DEEP_JUDGEMENTS and n_deep < max_deep
        if deep:
            n_deep += 1
            kind, tags, exercise = classify(r, by_ply.get(r["ply"] - 1), evaluator, nodes, accept_nodes)
        else:
            kind, tags, exercise = _shallow(r)
        if not exercise["accept"] and not exercise["solution"]:
            continue
        mid = f"{game_id}:{r['ply']}"
        board = chess.Board(r["fen_before"])
        doc = {
            "game_id": game_id, "ply": r["ply"], "player_id": pid, "color": color,
            "end_time": game.get("end_time"), "time_class": game.get("time_class"),
            "fen_before": r["fen_before"], "played_uci": r["uci"], "played_san": r["san"],
            "best_uci": r.get("best_uci"), "loss": r["loss"], "judgement": r["judgement"],
            "phase": r.get("phase"), "clock_pct": r.get("clock_pct"),
            "opening_family": opening_family,
            "endgame_type": endgame_type(board) if r.get("phase") == "endgame" else None,
            "kind": kind, "motifs": tags, "exercise": exercise,
            "deep": deep,   # False: classified from pass-1 data only (kind defaults to positional)
        }
        db.mistakes.update_one({"_id": mid}, {"$set": doc, "$setOnInsert": {"created_at": now}}, upsert=True)
        ids.append(mid)
        n_unique += exercise["mode"] == "unique"
        motif_updates[f"moves.{index[r['ply']]}.motifs"] = tags

    # A re-analysis may have changed judgements: drop this colour's stale mistakes.
    db.mistakes.delete_many({"game_id": game_id, "color": color, "_id": {"$nin": ids}})
    if motif_updates:
        db.game_moves.update_one({"_id": game_id}, {"$set": motif_updates})
    db.games.update_one({"_id": game_id}, {"$set": {f"analysis.mined.{color}": True}})
    if pid:
        jobs.enqueue(db, "stats_player", f"stats:{pid}", {"player_id": pid}, priority=1)
    return {"mistakes": len(ids), "unique": n_unique}
