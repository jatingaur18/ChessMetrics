"""Practice endpoints: /api/practice/*, /api/mistakes (CONTRACTS.md "Practice").

Answers are checked server-side; /next never includes the solution or accept set.
Only the final outcome of an attempt updates FSRS and writes `review_log`.
"""
import chess
from flask import Blueprint, request

from ..db import get_db
from ..practice import srs
from .common import current_user, error, login_required, page_args, resolve_player

bp = Blueprint("practice", __name__)


def _mistake(user, mistake_id):
    m = get_db().mistakes.find_one({"_id": mistake_id})
    if m is None or m.get("player_id") not in user.get("linked_players", []):
        return None
    return m


def _public(m):
    """A mistake without its answer."""
    out = {k: v for k, v in m.items() if k not in ("_id", "exercise")}
    out["mistake_id"] = m["_id"]
    ex = m.get("exercise") or {}
    out["exercise"] = {"mode": ex.get("mode"), "start_fen": ex.get("start_fen")}
    return out


def _parse(board, uci):
    try:
        move = chess.Move.from_uci(uci)
    except (ValueError, TypeError):
        return None
    return move if move in board.legal_moves else None


def check_answer(exercise, moves):
    """("continue", reply) | ("correct", None) | ("wrong", None).

    Any legal move that delivers checkmate is accepted in place of the expected one.
    """
    board = chess.Board(exercise["start_fen"])
    if exercise["mode"] == "retry":
        move = _parse(board, moves[0])
        if move is None:
            return "wrong", None
        board.push(move)
        return ("correct" if moves[0] in exercise["accept"] or board.is_checkmate() else "wrong"), None
    sol = exercise["solution"]
    for i, uci in enumerate(moves):
        k = 2 * i
        move = _parse(board, uci)
        if move is None or k >= len(sol):
            return "wrong", None
        board.push(move)
        if board.is_checkmate():
            return "correct", None
        if uci != sol[k]:
            return "wrong", None
        if k + 1 >= len(sol):
            return "correct", None
        if i == len(moves) - 1:
            return "continue", sol[k + 1]
        board.push_uci(sol[k + 1])
    return "wrong", None


def _card_out(card, m, is_new):
    ex = m["exercise"]
    return {"mistake_id": m["_id"], "start_fen": ex["start_fen"], "mode": ex["mode"], "color": m["color"],
            "kind": m.get("kind"), "motifs": m.get("motifs", []), "phase": m.get("phase"),
            "opening_family": m.get("opening_family"), "game_id": m["game_id"], "ply": m["ply"],
            "played_san": m.get("played_san"), "due": card.get("due"), "is_new": is_new}


@bp.get("/api/practice/next")
@login_required
def next_cards():
    try:
        limit = min(50, max(1, int(request.args.get("limit", 10))))
    except ValueError:
        return error(400, "bad limit")
    cards = srs.next_cards(get_db(), current_user(), limit, filters=srs.mistake_filters(request.args))
    return {"cards": [_card_out(c, m, new) for c, m, new in cards]}


@bp.post("/api/practice/<mistake_id>/answer")
@login_required
def answer(mistake_id):
    db, user = get_db(), current_user()
    m = _mistake(user, mistake_id)
    if m is None:
        return error(404, "no such exercise")
    body = request.get_json(silent=True) or {}
    moves = body.get("moves")
    if not isinstance(moves, list) or not moves or not all(isinstance(u, str) for u in moves):
        return error(400, "moves must be a non-empty list of uci strings")
    ms = body.get("ms")
    ms = int(ms) if isinstance(ms, (int, float)) and ms >= 0 else None
    hint_used = bool(body.get("hint_used"))
    ex = m["exercise"]

    status, reply = check_answer(ex, moves)
    if status == "continue":
        return {"correct": True, "done": False, "expected_reply": reply, "rating": None, "next_due": None}

    correct = status == "correct"
    t = srs.now_utc()
    card = srs.ensure_card(db, user, m, t)
    rating = srs.rating_for(correct, hint_used=hint_used, ms=ms,
                            median_ms=srs.median_solve_ms(db, user["_id"]) if correct else None)
    card = srs.review(db, card, rating, t)
    db.review_log.insert_one({"user_id": user["_id"], "mistake_id": m["_id"], "rating": int(rating),
                              "correct": correct, "hint_used": hint_used, "ms": ms,
                              "first_try_uci": moves[0], "reviewed_at": t})
    out = {"correct": correct, "done": True, "rating": int(rating), "next_due": card["due"],
           "solution": ex["solution"] if ex["mode"] == "unique" else ex["accept"][:1]}
    if ex["mode"] == "retry":
        out["accept"] = ex["accept"]
    return out


@bp.get("/api/practice/hint/<mistake_id>")
@login_required
def hint(mistake_id):
    m = _mistake(current_user(), mistake_id)
    if m is None:
        return error(404, "no such exercise")
    ex = m["exercise"]
    board = chess.Board(ex["start_fen"])
    if ex["mode"] == "retry":
        target = ex["accept"][0]
    else:
        try:   # ?step=<user moves already played>
            step = max(0, int(request.args.get("step", 0)))
        except ValueError:
            return error(400, "bad step")
        if 2 * step >= len(ex["solution"]):
            return error(400, "step past the end of the solution")
        for u in ex["solution"][:2 * step]:
            board.push_uci(u)
        target = ex["solution"][2 * step]
    sq = chess.Move.from_uci(target).from_square
    return {"hint": {"from_square": chess.square_name(sq), "piece": board.piece_at(sq).symbol().lower()}}


@bp.post("/api/practice/<mistake_id>/suspend")
@login_required
def suspend(mistake_id):
    db, user = get_db(), current_user()
    m = _mistake(user, mistake_id)
    if m is None:
        return error(404, "no such exercise")
    card = srs.ensure_card(db, user, m)
    db.srs_cards.update_one({"_id": card["_id"]}, {"$set": {"suspended": True}})
    return {"ok": True, "mistake_id": mistake_id, "suspended": True}


@bp.get("/api/practice/stats")
@login_required
def stats():
    return srs.deck_stats(get_db(), current_user())


@bp.get("/api/mistakes")
@login_required
def mistakes():
    pid = resolve_player()
    q = {**srs.mistake_filters(request.args), "player_id": pid}
    page, size = page_args()
    db = get_db()
    total = db.mistakes.count_documents(q)
    cur = db.mistakes.find(q).sort([("end_time", -1), ("ply", 1)]).skip((page - 1) * size).limit(size)
    return {"items": [_public(m) for m in cur], "total": total, "page": page, "page_size": size}
