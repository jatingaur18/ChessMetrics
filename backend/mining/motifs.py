"""Motif tagger for puzzle lines (PLAN.md §6.2).

tag(board, line) -> sorted Lichess puzzle theme names for `line` (uci list) played
from `board`, where the side to move is the attacker. Our own heuristics, written
from the theme definitions; not derived from lichess-puzzler code.

Heuristics (one line each):
  hangingPiece      first move captures an undefended non-pawn piece that didn't just recapture.
  fork              a non-king attacker move lands safely and attacks >= 2 enemy non-pawns,
                    each the king, worth more than the mover, or undefended.
  pin               after an attacker move an enemy piece is pinned to its king, and later in the
                    line it is captured or can't legally recapture on the next attacker capture.
  skewer            a slider attacks through a valuable enemy piece onto a cheaper one behind it,
                    and its next move captures that cheaper piece.
  discoveredAttack  an attacker move unmasks another slider onto the enemy king, or onto a piece
                    the attacker later captures.
  mate, mateIn1..5  the line ends in checkmate; N = number of attacker moves.
  backRankMate      mated king on its back rank, every checker on that rank, and the squares in
                    front of it blocked by its own pieces or covered (at least one own blocker).
  smotheredMate     knight mate with every square around the king held by its own pieces.
  sacrifice         the attacker's material balance dips >= 2 below its starting value during the
                    line (puzzle lines are winning by construction, so the material is recovered
                    or converted into mate).
  promotion         an attacker move promotes.
  exposedKing       the attacker has a queen and gives check, and the enemy king has no own pawns
                    on its file or the adjacent files within two ranks in front of it.
  *Endgame          rook/pawn/queen/bishop/knightEndgame from the start position's material.
"""
import chess
from chess import BISHOP, KING, KNIGHT, PAWN, QUEEN, ROOK

from ..analysis.endgame import endgame_type, material_diff

VALUE = {PAWN: 1, KNIGHT: 3, BISHOP: 3, ROOK: 5, QUEEN: 9, KING: 99}
SLIDERS = (BISHOP, ROOK, QUEEN)
ENDGAME_TAGS = {"pawn": "pawnEndgame", "rook": "rookEndgame", "queen": "queenEndgame",
                "bishop": "bishopEndgame", "same-colored bishops": "bishopEndgame",
                "opposite-colored bishops": "bishopEndgame", "knight": "knightEndgame"}


def _steps(board, line):
    """[(board_before, move, board_after)] for each ply of the line."""
    out, b = [], board.copy(stack=False)
    for u in line:
        m = chess.Move.from_uci(u) if isinstance(u, str) else u
        a = b.copy(stack=False)
        a.push(m)
        out.append((b, m, a))
        b = a
    return out


def _bad_spot(board, sq):
    """The piece on `sq` can be won: attacked, and undefended or attacked by something cheaper."""
    piece = board.piece_at(sq)
    attackers = board.attackers(not piece.color, sq)
    if not attackers:
        return False
    if not board.attackers(piece.color, sq):
        return True
    return min(VALUE[board.piece_type_at(a)] for a in attackers) < VALUE[piece.piece_type]


def endgame_tags(board):
    t = ENDGAME_TAGS.get(endgame_type(board))
    return [t] if t else []


def hanging_piece(steps, prev_capture_square=None):
    b, m, _ = steps[0]
    victim = b.piece_at(m.to_square)
    if victim is None or victim.piece_type in (PAWN, KING):
        return False
    if prev_capture_square == m.to_square:   # recapture in a trade
        return False
    return not b.attackers(victim.color, m.to_square)


def fork(steps):
    for _, m, a in steps[::2]:
        piece = a.piece_at(m.to_square)
        if piece.piece_type == KING or a.is_checkmate() or _bad_spot(a, m.to_square):
            continue
        n = 0
        for sq in a.attacks(m.to_square):
            t = a.piece_at(sq)
            if t and t.color != piece.color and t.piece_type != PAWN and (
                    t.piece_type == KING or VALUE[t.piece_type] > VALUE[piece.piece_type]
                    or not a.attackers(t.color, sq)):
                n += 1
        if n >= 2:
            return True
    return False


def pin(steps):
    for i in range(0, len(steps), 2):
        a = steps[i][2]
        defender = a.turn
        later = steps[i + 2::2]
        for sq, p in a.piece_map().items():
            if p.color != defender or p.piece_type == KING or not a.is_pinned(defender, sq):
                continue
            if any(m.to_square == sq and b.piece_at(sq) == p for b, m, _ in later):
                return True
            if later:
                b2, m2, a2 = later[0]
                if (b2.is_capture(m2) and m2.to_square in a.attacks(sq) and a2.piece_at(sq) == p
                        and chess.Move(sq, m2.to_square) not in a2.legal_moves):
                    return True
    return False


def _aligned(piece_type, s1, s2):
    if not chess.ray(s1, s2):
        return False
    straight = chess.square_rank(s1) == chess.square_rank(s2) or chess.square_file(s1) == chess.square_file(s2)
    return piece_type == QUEEN or (piece_type == ROOK) == straight


def skewer(steps):
    for i in range(0, len(steps) - 2, 2):
        _, m, a = steps[i]
        piece = a.piece_at(m.to_square)
        b2, m2, _ = steps[i + 2]
        if piece.piece_type not in SLIDERS or m2.from_square != m.to_square or not b2.is_capture(m2):
            continue
        y = a.piece_at(m2.to_square)       # the piece behind, as it stood after the skewering move
        if y is None or y.color == piece.color or not _aligned(piece.piece_type, m.to_square, m2.to_square):
            continue
        between = [s for s in chess.SquareSet(chess.between(m.to_square, m2.to_square)) if a.piece_at(s)]
        if len(between) == 1:
            x = a.piece_at(between[0])
            if x.color != piece.color and VALUE[x.piece_type] > VALUE[y.piece_type]:
                return True
    return False


def discovered_attack(steps):
    for i in range(0, len(steps), 2):
        _, m, a = steps[i]
        me = not a.turn
        captured_later = {mm.to_square for b, mm, _ in steps[i + 2::2] if b.is_capture(mm)}
        for sq in a.pieces(BISHOP, me) | a.pieces(ROOK, me) | a.pieces(QUEEN, me):
            if sq == m.to_square:
                continue
            for t in a.attacks(sq):
                tp = a.piece_at(t)
                if (tp and tp.color != me and tp.piece_type != PAWN
                        and chess.BB_SQUARES[m.from_square] & chess.between(sq, t)
                        and (tp.piece_type == KING or t in captured_later)):
                    return True
    return False


def mate_tags(final, attacker_moves):
    if not final.is_checkmate():
        return []
    tags = ["mate"]
    if attacker_moves <= 5:
        tags.append(f"mateIn{attacker_moves}")
    loser = final.turn
    k = final.king(loser)
    ring = chess.SquareSet(chess.BB_KING_ATTACKS[k])
    checkers = final.checkers()
    own = lambda s: final.piece_at(s) is not None and final.piece_at(s).color == loser
    if all(final.piece_type_at(c) == KNIGHT for c in checkers) and all(own(s) for s in ring):
        tags.append("smotheredMate")
    back = 0 if loser == chess.WHITE else 7
    if chess.square_rank(k) == back and all(chess.square_rank(c) == back for c in checkers):
        fwd = back + (1 if loser == chess.WHITE else -1)
        front = [s for s in ring if chess.square_rank(s) == fwd]
        if any(own(s) for s in front) and all(own(s) or final.is_attacked_by(not loser, s) for s in front):
            tags.append("backRankMate")
    return tags


def sacrifice(board, steps):
    attacker = board.turn
    start = material_diff(board, attacker)
    return any(material_diff(a, attacker) <= start - 2 for _, _, a in steps)


def exposed_king(board, steps):
    attacker = board.turn
    if not board.pieces(QUEEN, attacker) or not any(a.is_check() for _, _, a in steps[::2]):
        return False
    k = board.king(not attacker)
    f, r = chess.square_file(k), chess.square_rank(k)
    d = 1 if attacker == chess.BLACK else -1      # "in front" for the defending king
    shield = [chess.square(ff, rr) for ff in (f - 1, f, f + 1) for rr in (r + d, r + 2 * d)
              if 0 <= ff < 8 and 0 <= rr < 8]
    return not any(board.piece_at(s) == chess.Piece(PAWN, not attacker) for s in shield)


def tag(board, line, prev_capture_square=None):
    """Themes for `line` from `board` (attacker to move). Includes endgame tags."""
    tags = set(endgame_tags(board))
    if not line:
        return sorted(tags)
    steps = _steps(board, line)
    checks = [
        ("hangingPiece", hanging_piece(steps, prev_capture_square)),
        ("fork", fork(steps)),
        ("pin", pin(steps)),
        ("skewer", skewer(steps)),
        ("discoveredAttack", discovered_attack(steps)),
        ("sacrifice", sacrifice(board, steps)),
        ("promotion", any(m.promotion for _, m, _ in steps[::2])),
        ("exposedKing", exposed_king(board, steps)),
    ]
    tags.update(name for name, hit in checks if hit)
    tags.update(mate_tags(steps[-1][2], (len(steps) + 1) // 2))
    return sorted(tags)
