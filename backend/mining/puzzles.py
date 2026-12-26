"""Puzzle lines and accept sets for exercises (PLAN.md §6.1).

Our own implementation of the ideas behind the Lichess puzzle generator (not its
code): an attacker move counts only when it is clearly the one move, and the line
is extended while that stays true and the attacker stays winning.

Evaluator lines are White-POV {cp, mate, pv}; mates are folded into cp, so a mate
for the attacker always passes the +200 cp test.
"""
import chess

from ..analysis.labels import cp_pov, mate_pov
from ..analysis.winpct import pov_win, win_chances

MAX_PLIES = 9           # longest solution, in plies
MIN_WIN_CP = 200        # attacker must stay at least this far ahead
ONLY_GAP = 0.7          # win_chances(best) - win_chances(second), on the -1..1 scale
MATE1_SECOND_MAX = 0.6  # a mate in 1 is unique if the second move isn't winning ...
ACCEPT_WIN_GAP = 4.0    # retry mode: Win% points behind the best move
ACCEPT_MULTIPV = 3      # candidate answers for retry exercises (searched at config.ACCEPT_NODES)


def _wc(line, color):
    wc = win_chances(line["cp"])
    return wc if color == chess.WHITE else -wc


def _mate_for(line, color):
    """Mate distance for `color` if this line mates for them, else None."""
    m = mate_pov(line, color == chess.WHITE)
    return m if m is not None and m > 0 else None


def is_only_move(board, lines, attacker):
    """True if the engine's best move for `attacker` is the only good move (lines: MultiPV >= 2)."""
    if board.legal_moves.count() == 1:
        return True
    if len(lines) < 2:
        return False
    best, second = lines[0], lines[1]
    if _mate_for(best, attacker) == 1:   # ... or isn't itself a mate
        return _wc(second, attacker) <= MATE1_SECOND_MAX or _mate_for(second, attacker) is None
    return _wc(best, attacker) > _wc(second, attacker) + ONLY_GAP


def find_line(board, evaluator, nodes, first_lines=None):
    """Forcing line for the side to move in `board`, or None.

    Returns {"line": [uci], "mate": bool}; the line has odd length and ends on an
    attacker move. `first_lines` (MultiPV >= 2 for `board`) saves one search.
    """
    attacker = board.turn
    b = board.copy(stack=False)
    seen = {b.epd()}
    line, lines = [], first_lines
    while len(line) < MAX_PLIES:
        if b.turn == attacker:
            lines = lines or evaluator.evaluate(b, nodes, 2)
            if (not lines or not lines[0]["pv"] or cp_pov(lines[0], attacker == chess.WHITE) < MIN_WIN_CP
                    or not is_only_move(b, lines, attacker)):
                break
        else:
            lines = lines or evaluator.evaluate(b, nodes, 1)
            if not lines or not lines[0]["pv"]:
                break
        move = chess.Move.from_uci(lines[0]["pv"][0])
        if move not in b.legal_moves:
            break
        b.push(move)
        if b.epd() in seen:          # repetition: the attack has run out
            break
        seen.add(b.epd())
        line.append(move.uci())
        lines = None
        if b.is_game_over():
            break
    if len(line) % 2 == 0:
        line = line[:-1]
    if not line:
        return None
    final = board.copy(stack=False)
    for u in line:
        final.push_uci(u)
    mate = final.is_checkmate()
    if len(line) == 1 and not mate:
        return None
    return {"line": line, "mate": mate}


def accept_set(lines, mover, played_uci=None):
    """First moves within ACCEPT_WIN_GAP Win% of the best (plus any mate); best always included.

    The played move is dropped unless it is the engine's best.
    """
    white = mover == chess.WHITE
    lines = [ln for ln in lines if ln.get("pv")]
    if not lines:
        return []
    best = pov_win(lines[0]["cp"], white)
    out = []
    for ln in lines:
        u = ln["pv"][0]
        if u in out:
            continue
        if best - pov_win(ln["cp"], white) < ACCEPT_WIN_GAP or _mate_for(ln, mover):
            out.append(u)
    return [u for u in out if u != played_uci or u == out[0]]
