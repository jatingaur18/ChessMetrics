"""Analyse one game for BOTH colours (PLAN.md §5, §9.3).

analyse_game(pgn_text, evaluator) -> {"summary": {...}, "moves": [...]}
Pure function of the PGN plus engine output: no database access here.
"""
import io

import chess
import chess.pgn

from .. import config
from . import book, clocks, divider, endgame, labels, openings
from .winpct import game_accuracy, move_accuracy, pov_win, slice_accuracy


class SkipGame(Exception):
    """The game can't or shouldn't be analysed (variant, no moves, unparseable)."""


LABELS = ["brilliant", "great", "best", "excellent", "good", "book", "forced",
          "inaccuracy", "mistake", "miss", "blunder"]
WINNING, LOSING = 75.0, 25.0


def parse(pgn_text):
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None or game.errors:
        raise SkipGame("unparseable PGN")
    variant = game.headers.get("Variant", "Standard")
    if variant.lower() not in ("standard", "chess"):
        raise SkipGame(f"variant {variant}")
    if game.headers.get("SetUp") == "1" or "FEN" in game.headers:
        raise SkipGame("non-standard start position")
    boards, moves, clk = [game.board()], [], []
    for node in game.mainline():
        moves.append(node.move)
        b = boards[-1].copy(stack=False)
        b.push(node.move)
        boards.append(b)
        clk.append(node.clock())
    if not moves:
        raise SkipGame("no moves")
    return game, boards, moves, clk


def _nodes_for(headers):
    base, inc = clocks.parse_time_control(headers.get("TimeControl"))
    if base is not None and clocks.estimate_total(base, inc) < 480:   # bullet / blitz
        return config.PASS1_NODES_FAST
    return config.PASS1_NODES


def analyse_game(pgn_text, evaluator, nodes=None, refine=True, game_key=None, recheck_nodes=None):
    game, boards, moves, clk = parse(pgn_text)
    headers = game.headers
    nodes = nodes or _nodes_for(headers)
    key = game_key or object()

    # Pass 1: every position once. evals[p] describes the position after ply p.
    evals = [evaluator.evaluate(b, nodes, 1, ply=i, game_key=key)[0] for i, b in enumerate(boards)]
    n_book = book.book_prefix_length(boards, moves)
    recheck_nodes = config.RECHECK_NODES if recheck_nodes is None else recheck_nodes
    rechecked = _recheck(evals, boards, n_book, evaluator, recheck_nodes, key) if recheck_nodes > nodes else 0
    cps = [e["cp"] for e in evals]

    middle, end = divider.divide(boards)
    base, inc = clocks.parse_time_control(headers.get("TimeControl"))
    clock_rows = clocks.clock_fields(clk, base, inc)

    rows = []
    for p in range(1, len(boards)):
        before_board, move = boards[p - 1], moves[p - 1]
        white = before_board.turn == chess.WHITE
        before, after = evals[p - 1], evals[p]
        win_before, win_after = pov_win(before["cp"], white), pov_win(after["cp"], white)
        loss = round(max(0.0, win_before - win_after), 2)
        best_uci = before["pv"][0] if before["pv"] else None
        judged = labels.judgement(before, after, white, loss)
        is_book = p <= n_book
        forced = before_board.legal_moves.count() == 1
        played_best = best_uci == move.uci()
        label = labels.base_label(is_book=is_book, forced=forced, played_best=played_best,
                                  judged=judged, loss=loss)
        opp_prev = rows[-1] if rows else None
        if labels.is_miss(label, win_before, win_after, opp_prev):
            label = "miss"
        piece = before_board.piece_at(move.from_square)
        rows.append({
            "ply": p, "color": "white" if white else "black",
            "san": before_board.san(move), "uci": move.uci(),
            "piece": chess.piece_symbol(piece.piece_type) if piece else None,
            "is_capture": before_board.is_capture(move), "is_check": before_board.gives_check(move),
            "is_castle": before_board.is_castling(move),
            "fen_before": before_board.fen(), "best_uci": best_uci,
            "cp_before": before["cp"], "mate_before": before.get("mate"),
            "cp_after": after["cp"], "mate_after": after.get("mate"),
            "win_before": round(win_before, 2), "win_after": round(win_after, 2), "loss": loss,
            "accuracy": round(move_accuracy(win_before, win_after), 2),
            "judgement": judged, "label": label,
            "phase": divider.phase_of(p, middle, end), "is_book": is_book,
            **clock_rows[p - 1],
            "material_diff": endgame.material_diff(before_board, before_board.turn),
            "motifs": [],
        })

    if refine:
        _refine(rows, boards, moves, evaluator, nodes * 2, key)

    summary = _summary(headers, boards, moves, rows, cps, n_book, middle, end, nodes)
    summary["rechecked"] = rechecked
    return {"summary": summary, "moves": rows}


def _flagged(evals, boards, n_book):
    """Plies whose pass-1 evals say the move lost >= an inaccuracy (or hit a mate rule)."""
    out = []
    for p in range(n_book + 1, len(boards)):
        white = boards[p - 1].turn == chess.WHITE
        loss = max(0.0, pov_win(evals[p - 1]["cp"], white) - pov_win(evals[p]["cp"], white))
        if loss >= labels.INACCURACY or labels.judgement(evals[p - 1], evals[p], white, loss):
            out.append(p)
    return out


def _recheck(evals, boards, n_book, evaluator, nodes, key, rounds=3):
    """Re-search both positions of every flagged move at `nodes`, in place.

    A shallow search overstates errors (both "best" and "after" are noisy), so most false
    inaccuracies disappear here. A re-searched position can create a new depth mismatch
    with its neighbour, so repeat for newly flagged plies (a few rounds at most).
    Returns the number of positions re-searched.
    """
    done = set()
    for _ in range(rounds):
        todo = sorted({i for p in _flagged(evals, boards, n_book) for i in (p - 1, p)} - done)
        if not todo:
            break
        for i in todo:   # forward order: the hash from the previous position helps
            evals[i] = evaluator.evaluate(boards[i], nodes, 1, ply=i, game_key=key)[0]
        done.update(todo)
    return len(done)


def _refine(rows, boards, moves, evaluator, nodes, key):
    """MultiPV-2 checks on a few critical moves -> Great (only move) / Brilliant (sound sacrifice).

    Gates (WintrChess's "critical move candidate"): second-best not already winning
    (< ~+700 cp), not worse than equal after the move, not a check evasion or promotion.
    Great: the played move is PV1 and PV2 would lose >= GREAT_GAP Win%.
    Brilliant: a piece sacrifice that loses < 2 Win% (best or nearly best).
    """
    candidates = []
    for r in rows:
        p = r["ply"]
        board, move = boards[p - 1], moves[p - 1]
        if board.is_check() or move.promotion or r["win_after"] < labels.NOT_BAD_AFTER:
            continue
        if r["label"] not in ("best", "excellent") or r["win_before"] >= labels.ALREADY_WINNING:
            continue
        sac = labels.sacrificed_piece(board, move) if r["loss"] < labels.BRILLIANT_MAX_LOSS else None
        if r["label"] != "best" and not sac:
            continue
        punished = p >= 2 and rows[p - 2]["loss"] >= labels.INACCURACY
        critical = 15 <= r["win_before"] <= 85
        if sac or (punished and critical):
            candidates.append((0 if sac else 1, -rows[p - 2]["loss"] if p >= 2 else 0, r, sac))
    candidates.sort(key=lambda c: (c[0], c[1]))
    for _, _, r, sac in candidates[:config.MAX_REFINE_PER_GAME]:
        p = r["ply"]
        white = r["color"] == "white"
        lines = evaluator.evaluate(boards[p - 1], nodes, 2, ply=p, game_key=key)
        if not lines or not lines[0]["pv"]:
            continue
        is_top = lines[0]["pv"][0] == r["uci"]
        win_first = pov_win(lines[0]["cp"], white)
        win_second = pov_win(lines[1]["cp"], white) if len(lines) > 1 else None
        ok = labels.critical_candidate(win_second=win_second if win_second is not None else r["win_after"],
                                       win_after=r["win_after"], in_check=False, promotion=False)
        if not ok:
            continue
        if sac:
            r["label"] = "brilliant"
            r["sacrifice_square"] = sac
        elif is_top and win_second is not None and win_first - win_second >= labels.GREAT_GAP:
            r["label"] = "great"
        if is_top and win_second is not None:
            r["pv2_gap"] = round(win_first - win_second, 2)


def _reached(rows, color, test):
    """True if `test(win)` held after two consecutive own moves."""
    streak = 0
    for r in rows:
        if r["color"] != color:
            continue
        streak = streak + 1 if test(r["win_after"]) else 0
        if streak >= 2:
            return True
    return False


def _summary(headers, boards, moves, rows, cps, n_book, middle, end, nodes):
    n = len(rows)
    acc_w, acc_b = game_accuracy(cps[1:], True, cps[0])
    phases = {"middle_ply": middle, "end_ply": end, "accuracy": {}}
    if middle is not None:
        spans = {"opening": (1, middle - 1),
                 "middlegame": (middle, (end - 1) if end is not None else n),
                 "endgame": (end, n) if end is not None else None}
        for name, span in spans.items():
            if span and span[0] <= span[1]:
                w, b = slice_accuracy(cps, max(1, span[0]), min(n, span[1]))
                phases["accuracy"][name] = {"white": w, "black": b}
    pb_w, pb_b = slice_accuracy(cps, n_book + 1, n) if n_book < n else (None, None)
    opening = openings.classify(boards) or openings.from_headers(headers)
    eg = endgame.classify_segment(boards, moves, end)
    counts = {c: {lab: 0 for lab in LABELS} for c in ("white", "black")}
    losses = {"white": [], "black": []}
    for r in rows:
        counts[r["color"]][r["label"]] += 1
        losses[r["color"]].append(r["loss"])
    # Mean expected points lost per move, in Win% points: additive, unlike accuracy (a modern ACPL).
    avg_loss = {c: round(sum(v) / len(v), 2) if v else None for c, v in losses.items()}
    peaks = {}
    for c in ("white", "black"):
        wins = [r["win_after"] if r["color"] == c else 100 - r["win_after"] for r in rows]
        peaks[c] = {"max_win": round(max(wins), 2), "min_win": round(min(wins), 2),
                    "reached_winning": _reached(rows, c, lambda w: w >= WINNING),
                    "reached_losing": _reached(rows, c, lambda w: w <= LOSING)}
    key_moments = [r["ply"] for r in sorted(rows, key=lambda r: -r["loss"])[:5] if r["loss"] >= labels.INACCURACY]
    return {
        "version": config.ANALYSIS_VERSION, "engine_id": config.ENGINE_ID, "nodes": nodes,
        "plies": n,
        "accuracy": {"white": acc_w, "black": acc_b},
        "post_book_accuracy": {"white": pb_w, "black": pb_b},
        "avg_loss": avg_loss,
        "phases": phases,
        "opening": opening,
        "book_exit_ply": n_book,
        "left_book_by": (("white" if n_book % 2 == 0 else "black") if n_book < n else None),
        "eval_at_middlegame": cps[middle] if middle is not None else None,
        "endgame": eg,
        "peaks": peaks,
        "counts": counts,
        "key_moments": sorted(key_moments),
        "mined": {"white": False, "black": False},
    }
