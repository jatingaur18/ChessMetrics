"""Move judgements and display labels (PLAN.md §5.2).

Grading works on expected-score loss: the mover's Win% (Lichess curve) before the move,
from the engine's best line, minus their Win% after it. One Win% point = 0.01 expected points.

judgement: severity, None | "inaccuracy" | "mistake" | "blunder". Chess.com Classification V2
           cutoffs on expected points lost: 0.05 / 0.10 / 0.20 = 5 / 10 / 20 Win% points.
           Mate rules (walking into mate, letting a mate go) follow Lichess's Advice.scala.
label:     what the UI shows: book, forced, best, excellent (< 2), good (< 5), inaccuracy,
           mistake, blunder, miss, great, brilliant.
           Great / Brilliant gates follow WintrChess's open reimplementation of Chess.com's
           Game Review; the Miss thresholds are our own heuristic (Chess.com doesn't publish them).
"""
import chess

from .endgame import VALUES

INACCURACY, MISTAKE, BLUNDER = 5.0, 10.0, 20.0   # Win% points, mover POV (Chess.com V2)
EXCELLENT, GOOD = 2.0, 5.0

# Great / Brilliant ("critical move candidate", WintrChess)
GREAT_GAP = 10.0          # Win%(PV1) - Win%(PV2): the second-best move would lose >= 10%
ALREADY_WINNING = 93.0    # second-best already this good (~ +700 cp) -> nothing special about the move
NOT_BAD_AFTER = 50.0      # must not be worse than equal after a Great / Brilliant move
BRILLIANT_MAX_LOSS = 2.0  # a brilliant sacrifice is best or nearly best

# Miss: the opponent handed you a win and you gave it back (heuristic)
MISS_OPP_LOSS = 10.0      # opponent's previous move lost >= 10%
MISS_WINNING = 80.0       # the best reply would have left you clearly winning
MISS_AFTER = 65.0         # ...but after your move you no longer are
MISS_FLOOR = 40.0         # below this you are losing: that stays a blunder

SEVERITY = {None: 0, "inaccuracy": 1, "mistake": 2, "blunder": 3}


def mate_pov(entry, white):
    """Signed mate distance from the mover's POV (positive = mover mates), or None."""
    m = entry.get("mate")
    if m is None:
        return None
    flip = 1 if white else -1
    if m == 0:  # terminal checkmate: no distance, sign carried by cp
        return 0.5 * flip * (1 if entry["cp"] > 0 else -1)
    return m * flip


def cp_pov(entry, white):
    return entry["cp"] if white else -entry["cp"]


def judgement(before, after, white, loss):
    """before/after are evaluator entries (White POV); loss is the mover-POV Win% drop."""
    mb, ma = mate_pov(before, white), mate_pov(after, white)
    if mb is None and ma is not None and ma < 0:                     # MateCreated
        prev = cp_pov(before, white)
        return "inaccuracy" if prev < -999 else "mistake" if prev < -700 else "blunder"
    if mb is not None and mb > 0 and (ma is None or ma < 0):         # MateLost
        nxt = cp_pov(after, white) if ma is None else -10**6
        return "inaccuracy" if nxt > 999 else "mistake" if nxt > 700 else "blunder"
    if mb is not None and mb > 0 and ma is not None and ma > 0:      # MateDelayed
        return None
    if loss >= BLUNDER:
        return "blunder"
    if loss >= MISTAKE:
        return "mistake"
    if loss >= INACCURACY:
        return "inaccuracy"
    return None


def base_label(*, is_book, forced, played_best, judged, loss):
    if is_book:
        return "book"
    if forced:
        return "forced"
    if played_best:
        return "best"
    if judged:
        return judged
    if loss < EXCELLENT:
        return "excellent"
    return "good"


def is_miss(label, win_best, win_after, opp_prev):
    """The opponent just lost >= 10%, the best reply would have left us clearly winning,
    and our move gave most of it back without leaving us outright lost (that stays a blunder).

    win_best / win_after: mover-POV Win% before (best line) and after the played move.
    """
    if not opp_prev or opp_prev["loss"] < MISS_OPP_LOSS:
        return False
    if label not in ("inaccuracy", "mistake") and not (label == "blunder" and win_after >= MISS_FLOOR):
        return False
    return win_best >= MISS_WINNING and win_after < MISS_AFTER


def critical_candidate(*, win_second, win_after, in_check, promotion):
    """Shared gate for Great and Brilliant: the position wasn't already decided, isn't
    worse than equal afterwards, and the move wasn't a check evasion or a promotion."""
    return (win_second < ALREADY_WINNING and win_after >= NOT_BAD_AFTER
            and not in_check and not promotion)


def _value(pt):
    return 99 if pt == chess.KING else VALUES[pt]


def _en_prise(board, sq, color, min_value=0):
    """A `color` non-pawn piece on `sq` worth more than `min_value` that the other side can win:
    attacked, and either undefended or attacked by something cheaper."""
    piece = board.piece_at(sq)
    if not piece or piece.color != color or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    value = VALUES[piece.piece_type]
    if value <= min_value:
        return False
    attackers = board.attackers(not color, sq)
    if not attackers:
        return False
    cheapest = min(_value(board.piece_at(a).piece_type) for a in attackers)
    return not board.attackers(color, sq) or cheapest < value


def sacrificed_piece(board_before, move):
    """Square of a mover's non-pawn piece that `move` gives up (a sacrifice), else None.

    The piece must be en prise after the move (worth more than whatever the move captured),
    be newly en prise (or be the piece that moved: an already-hanging piece is a forced
    choice, not a sacrifice), and the opponent must be able to take it legally right now
    (a check or a counter-threat that stops the capture is not a sacrifice).
    """
    if board_before.is_check() or move.promotion:
        return None
    me = board_before.turn
    captured = board_before.piece_at(move.to_square)
    if board_before.is_en_passant(move):
        captured_value = 1
    else:
        captured_value = VALUES[captured.piece_type] if captured else 0
    after = board_before.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return None
    for sq in after.pieces(chess.KNIGHT, me) | after.pieces(chess.BISHOP, me) | \
            after.pieces(chess.ROOK, me) | after.pieces(chess.QUEEN, me):
        if not _en_prise(after, sq, me, captured_value):
            continue
        if sq != move.to_square and _en_prise(board_before, sq, me):
            continue
        if not any(m.to_square == sq for m in after.generate_legal_captures()):
            continue
        return chess.square_name(sq)
    return None
