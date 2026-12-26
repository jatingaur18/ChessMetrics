"""Clock parsing from PGN [%clk] comments and the TimeControl header."""


def parse_time_control(tc):
    """'600+5' -> (600, 5); '180' -> (180, 0); daily '1/86400' or '-' -> (None, None)."""
    if not tc or tc == "-" or "/" in tc:
        return None, None
    base, _, inc = tc.partition("+")
    try:
        return int(base), int(inc or 0)
    except ValueError:
        return None, None


def estimate_total(base, inc):
    """Lichess estimateTotalTime: base + 40 * increment."""
    return base + 40 * inc


def clock_fields(clocks, base, inc):
    """clocks[i] = seconds left after ply i+1 (or None). Returns per-ply dicts."""
    out = []
    total = estimate_total(base, inc) if base is not None else None
    for i, left in enumerate(clocks):
        prev = clocks[i - 2] if i >= 2 else (base if base is not None else None)
        move_time = None
        if left is not None and prev is not None:
            move_time = round(max(0.0, prev - left + (inc or 0)), 2)
        pct = round(100 * left / total, 1) if (left is not None and total) else None
        out.append({"clock_left": left, "move_time": move_time, "clock_pct": pct})
    return out


def clock_band(pct):
    """Lichess Insights time-pressure bands."""
    if pct is None:
        return None
    if pct <= 3:
        return "<=3%"
    if pct <= 10:
        return "3-10%"
    if pct <= 25:
        return "10-25%"
    if pct <= 50:
        return "25-50%"
    return ">=50%"
