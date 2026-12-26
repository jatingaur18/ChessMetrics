"""Endgame type by material (our own classification; names follow common usage)."""
import chess
from chess import BISHOP, BLACK, KNIGHT, PAWN, QUEEN, ROOK, WHITE

VALUES = {PAWN: 1, KNIGHT: 3, BISHOP: 3, ROOK: 5, QUEEN: 9, chess.KING: 0}


def material(board, color):
    return sum(VALUES[p.piece_type] for p in board.piece_map().values() if p.color == color)


def material_diff(board, color):
    return material(board, color) - material(board, not color)


def signature(board):
    def side(c):
        return "K" + "".join(sym * len(board.pieces(pt, c)) for pt, sym in
                             ((QUEEN, "Q"), (ROOK, "R"), (BISHOP, "B"), (KNIGHT, "N"), (PAWN, "P")))
    return f"{side(WHITE)}v{side(BLACK)}"


def endgame_type(board):
    n = lambda pt, c: len(board.pieces(pt, c))
    q = {c: n(QUEEN, c) for c in (WHITE, BLACK)}
    r = {c: n(ROOK, c) for c in (WHITE, BLACK)}
    bi = {c: n(BISHOP, c) for c in (WHITE, BLACK)}
    kn = {c: n(KNIGHT, c) for c in (WHITE, BLACK)}
    Q, R, B, N = sum(q.values()), sum(r.values()), sum(bi.values()), sum(kn.values())
    M = B + N
    if Q == R == M == 0:
        return "pawn"
    if Q and not R and not M:
        return "queen"
    if R and not Q and not M:
        return "rook"
    if M and not Q and not R:
        if N == 0:
            if bi[WHITE] == bi[BLACK] == 1:
                wl = bool(board.pieces(BISHOP, WHITE) & chess.BB_LIGHT_SQUARES)
                bl = bool(board.pieces(BISHOP, BLACK) & chess.BB_LIGHT_SQUARES)
                return "opposite-colored bishops" if wl != bl else "same-colored bishops"
            return "bishop"
        if B == 0:
            return "knight"
        if bi[WHITE] + kn[WHITE] == 1 and bi[BLACK] + kn[BLACK] == 1:
            return "bishop vs knight"
        return "minor piece"
    if Q and R and not M:
        return "queen + rook"
    if R and M and not Q:
        for c in (WHITE, BLACK):
            if r[c] and not (bi[c] + kn[c]) and not r[not c] and (bi[not c] + kn[not c]):
                return "rook vs minor"
        return "rook + minor"
    if Q and not R and M:
        return "queen + minor"
    if q[WHITE] != q[BLACK]:
        return "queen vs pieces"
    return "mixed"


def classify_segment(boards, moves, end_ply):
    """Type of the first quiet endgame position (no capture in the previous 2 plies)."""
    if end_ply is None or end_ply >= len(boards):
        return None
    chosen = end_ply
    for p in range(end_ply, len(boards)):
        recent = [moves[i] for i in (p - 1, p - 2) if 0 <= i < len(moves)]
        prev_boards = [boards[i] for i in (p - 1, p - 2) if 0 <= i < len(moves)]
        if not any(b.is_capture(m) for b, m in zip(prev_boards, recent)):
            chosen = p
            break
    b = boards[chosen]
    return {"type": endgame_type(b), "signature": signature(b), "start_ply": end_ply}
