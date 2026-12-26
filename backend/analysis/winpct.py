"""Eval -> win probability -> accuracy.

Formulas follow Lichess's published method (https://lichess.org/page/accuracy);
this is an independent implementation, not lila code.
"""
import math

MATE_CP = 100_000  # internal White-POV centipawn value for "mate"


def score_to_cp(cp, mate):
    """(cp, mate) White POV -> single int. Mate in n is ±(MATE_CP - n)."""
    if mate is not None:
        if mate == 0:
            raise ValueError("mate=0 has no side; resolve terminal positions before calling")
        return (MATE_CP - abs(mate)) * (1 if mate > 0 else -1)
    return int(cp)


def win_pct(cp_white):
    """White-POV centipawns -> White Win% in [0, 100]. cp clamped to ±1000 (mate counts as ±1000)."""
    cp = max(-1000, min(1000, cp_white))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def win_chances(cp_white):
    """White-POV winning chances in [-1, 1] (Lichess scale)."""
    return (win_pct(cp_white) - 50) / 50


def pov_win(cp_white, white):
    w = win_pct(cp_white)
    return w if white else 100 - w


def move_accuracy(win_before, win_after):
    """Both arguments from the mover's point of view."""
    if win_after >= win_before:
        return 100.0
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * (win_before - win_after)) - 3.166924740191411
    return max(0.0, min(100.0, raw + 1))


def _std(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def game_accuracy(cps, white_first=True, initial_cp=15):
    """Lichess-style aggregate accuracy for a contiguous run of plies.

    cps[i]     White-POV cp of the position after the i-th ply of the slice.
    initial_cp White-POV cp of the position before the slice.
    Returns (white_accuracy, black_accuracy); None for a side with no moves.
    """
    wps = [win_pct(c) for c in [initial_cp] + list(cps)]
    n = len(wps)
    if n < 2:
        return None, None
    ws = max(2, min(8, len(cps) // 10))
    windows = [wps[:ws]] * (min(ws, n) - 2) + [wps[i:i + ws] for i in range(max(1, n - ws + 1))]
    weights = [max(0.5, min(12, _std(w))) for w in windows]
    acc = {True: [], False: []}
    for i in range(n - 1):
        white = (i % 2 == 0) == white_first
        p, q = (wps[i], wps[i + 1]) if white else (100 - wps[i], 100 - wps[i + 1])
        acc[white].append((move_accuracy(p, q), weights[min(i, len(weights) - 1)]))

    def agg(items):
        if not items:
            return None
        weighted = sum(a * w for a, w in items) / sum(w for _, w in items)
        harmonic = len(items) / sum(1 / max(1, a) for a, _ in items)
        return round((weighted + harmonic) / 2, 2)

    return agg(acc[True]), agg(acc[False])


def slice_accuracy(cps_by_ply, start_ply, end_ply):
    """Accuracy of plies start_ply..end_ply (inclusive, 1-based).

    cps_by_ply[p] = White-POV cp after ply p; cps_by_ply[0] = start position.
    """
    if start_ply > end_ply:
        return None, None
    seg = cps_by_ply[start_ply:end_ply + 1]
    return game_accuracy(seg, white_first=(start_ply % 2 == 1), initial_cp=cps_by_ply[start_ply - 1])
