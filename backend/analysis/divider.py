"""Game phase boundaries.

Port of scalachess Divider.scala (MIT, https://github.com/lichess-org/scalachess).
Ply p belongs to: opening if p < middle, endgame if end is not None and p >= end,
middlegame otherwise. If middle is None the game has no phase split.
"""
import chess
from chess import popcount


def majors_and_minors(b: chess.Board) -> int:
    return popcount(b.occupied & ~(b.kings | b.pawns))


def backrank_sparse(b: chess.Board) -> bool:
    return (popcount(chess.BB_RANK_1 & b.occupied_co[chess.WHITE]) < 4 or
            popcount(chess.BB_RANK_8 & b.occupied_co[chess.BLACK]) < 4)


def _score(y, w, bl):
    if w == 0:
        if bl == 1:
            return 1 + y
        if bl == 2:
            return 2 + (6 - y) if y < 6 else 0
        if bl in (3, 4):
            return 3 + (7 - y) if y < 7 else 0
        return 0
    if w == 1:
        return {0: 1 + (8 - y), 1: 5 + abs(4 - y), 2: 4 + (7 - y), 3: 5 + (7 - y)}.get(bl, 0)
    if w == 2:
        if bl == 0:
            return 2 + (y - 2) if y > 2 else 0
        return {1: 4 + (y - 1), 2: 7}.get(bl, 0)
    if w == 3:
        if bl == 0:
            return 3 + (y - 1) if y > 1 else 0
        return 5 + (y - 1) if bl == 1 else 0
    if w == 4:
        return 3 + (y - 1) if (bl == 0 and y > 1) else 0
    return 0


_REGIONS = [(0x0303 << (x + 8 * y), y + 1) for y in range(7) for x in range(7)]


def mixedness(b: chess.Board) -> int:
    w, bl = b.occupied_co[chess.WHITE], b.occupied_co[chess.BLACK]
    return sum(_score(yy, popcount(w & r), popcount(bl & r)) for r, yy in _REGIONS)


def divide(boards):
    """boards[0] = start position, boards[i] = position after ply i -> (middle, end)."""
    mid = next((i for i, b in enumerate(boards)
                if majors_and_minors(b) <= 10 or backrank_sparse(b) or mixedness(b) > 150), None)
    end = None
    if mid is not None:
        end = next((i for i, b in enumerate(boards) if majors_and_minors(b) <= 6), None)
    middle = mid if mid is not None and (end is None or mid < end) else None
    return middle, end


def phase_of(ply, middle, end):
    if middle is None:
        return "opening"
    if ply < middle:
        return "opening"
    if end is not None and ply >= end:
        return "endgame"
    return "middlegame"
