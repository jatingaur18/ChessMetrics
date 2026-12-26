"""Small numeric helpers shared by the stats modules (NaN-free rounding, rates, Wilson)."""
import heapq
import math


def rnd(x, nd=1):
    """Round, mapping None / NaN / inf to None."""
    if x is None:
        return None
    x = float(x)
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def mean(total, n, nd=1):
    return rnd(total / n, nd) if n else None


def pct(part, whole, nd=1):
    return rnd(100.0 * part / whole, nd) if whole else None


def per100(part, whole, nd=2):
    return rnd(100.0 * part / whole, nd) if whole else None


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def wilson(successes, n, z=1.96):
    """95% Wilson score interval for a proportion, as [lo, hi] in 0..1 (None if n == 0)."""
    if not n:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


class TopN:
    """Keeps the n items with the largest key (ties: first seen wins)."""

    def __init__(self, n=3):
        self.n, self.heap, self._i = n, [], 0

    def add(self, key, item):
        self._i += 1
        entry = (key, -self._i, item)
        if len(self.heap) < self.n:
            heapq.heappush(self.heap, entry)
        elif entry > self.heap[0]:
            heapq.heapreplace(self.heap, entry)

    def items(self):
        return [e[2] for e in sorted(self.heap, reverse=True)]


class Avg:
    """Running mean that ignores None."""
    __slots__ = ("s", "n")

    def __init__(self):
        self.s, self.n = 0.0, 0

    def add(self, x):
        if x is not None:
            self.s += x
            self.n += 1

    def get(self, nd=1):
        return mean(self.s, self.n, nd)
