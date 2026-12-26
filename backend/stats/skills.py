"""Skill areas (PLAN.md §7.2) and the peer-baseline hooks (§7.4).

Every area is a weighted mean of 0..100 components; components that can't be
computed (no data) are dropped and the remaining weights renormalised. A
`score` of None means no component was available.

  opening     0.4 clean%      share of games with no mistake/blunder by the player in the opening phase
              0.3 eval        clamp(50 + 2.5 * (mean player Win% at middlegame start - 50))
              0.3 post_book   mean post-book accuracy
  tactics     0.4 awareness   % of opponent mistakes/blunders punished
              0.3 allowed     clamp(100 - 12.5 * allowed_tactic mistakes per 100 moves)   (8/100 -> 0)
              0.3 missed      clamp(100 - 12.5 * missed_tactic mistakes per 100 moves)
              (allowed/missed need mined `mistakes`; dropped when there are none)
  middlegame  0.6 accuracy    mean middlegame accuracy
              0.4 blunders    clamp(100 - 16.67 * middlegame blunders per 100 moves)      (6/100 -> 0)
  endgame     0.5 accuracy    mean endgame accuracy
              0.25 conversion endgame conversion rate (reached winning inside the endgame -> won)
              0.25 saves      endgame save rate (reached losing inside the endgame -> drew/won)
  advantage_capitalization  1.0 conversion   whole-game conversion rate (Win% >= 75), time/abandon excluded
  resourcefulness           1.0 saves        whole-game save rate (Win% <= 25), time/abandon excluded
  time_management 0.4 pressure  clamp(100 - 10 * max(0, blunders/100 at clock <= 10% - blunders/100 at >= 25%))
                                (needs >= 20 moves in both band groups)
                  0.3 flagging  clamp(100 - 3.33 * flag-loss %)                             (30% -> 0)
                  0.3 budget    100 if clock used by move 15 <= 25% else clamp(100 - (used - 25) * 100/35)

Baselines
---------
`BASELINES` maps a 100-point rating band (e.g. 1200 = 1200..1299) to a partial
override of `DEFAULT_BASELINE`; an optional `"by_time_class": {tc: {...}}` inside
a band overrides further. It ships EMPTY: there is no peer data yet. Until it is
filled (ChessMetrics users per band, or an offline Lichess-DB pass), every
lookup falls back to `DEFAULT_BASELINE`, whose numbers are ROUGH PLACEHOLDERS
picked by hand for a ~1200-1600 club player. They are only used to rank
weaknesses; skills report `vs_baseline` only when a real table entry exists.
"""
import copy

from .util import clamp, pct, rnd

AREAS = ("opening", "tactics", "middlegame", "endgame", "advantage_capitalization",
         "resourcefulness", "time_management")

# Rough placeholders; see the module docstring.
DEFAULT_BASELINE = {
    "skills": {a: 50.0 for a in AREAS},
    "rates": {
        # mistakes + blunders per own move
        "phase_error": {"opening": 0.02, "middlegame": 0.06, "endgame": 0.06},
        "band_error": {"<=3%": 0.14, "3-10%": 0.09, "10-25%": 0.06, "25-50%": 0.05, ">=50%": 0.045},
        "endgame_error": {"_default": 0.06},
        # mined mistakes of one motif per own move, by kind
        "motif": {"missed_tactic": {"_default": 0.004}, "allowed_tactic": {"_default": 0.004}},
        # share of games reaching Win% >= 75 that were not won
        "blown": 0.25,
    },
}

BASELINES = {}   # {1200: {"skills": {...}, "rates": {...}, "by_time_class": {"blitz": {...}}}, ...}


def _merge(base, over):
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def rating_band(rating):
    return int(rating) // 100 * 100 if rating else None


def get_baseline(rating, time_class=None):
    """-> (baseline dict, source "table"|"default", band)."""
    band = rating_band(rating)
    base = copy.deepcopy(DEFAULT_BASELINE)
    entry = BASELINES.get(band)
    if not entry:
        return base, "default", band
    _merge(base, {k: v for k, v in entry.items() if k != "by_time_class"})
    _merge(base, (entry.get("by_time_class") or {}).get(time_class))
    return base, "table", band


def rate_for(table, key):
    return table.get(key, table.get("_default"))


def _score(components):
    avail = [c for c in components if c["score"] is not None]
    if not avail:
        return None
    w = sum(c["weight"] for c in avail)
    return rnd(sum(c["score"] * c["weight"] for c in avail) / w)


def _c(name, value, score, weight):
    return {"name": name, "value": rnd(value, 2), "score": rnd(score), "weight": weight}


def _inv(rate, per_point):
    return None if rate is None else clamp(100 - per_point * rate)


def skills(b, sec, baseline, source, band):
    """b: aggregate.Bucket; sec: its rendered sections."""
    ov, ph, eg, tm, tac = sec["overview"], sec["phases"], sec["endgames"], sec["time"], sec["tactics"]
    g, moves = b.games, b.moves
    mid_win = b.mid_win.get(2)
    mined = tac["mined_mistakes"] > 0

    def per100moves(kind):
        return 100.0 * b.kinds[kind] / moves if (mined and moves) else None

    def band_rate(names):
        m = sum(b.bands[n]["moves"] for n in names)
        return (100.0 * sum(b.bands[n]["blunders"] for n in names) / m) if m >= 20 else None

    low, high = band_rate(("<=3%", "3-10%")), band_rate(("25-50%", ">=50%"))
    pressure = max(0.0, low - high) if (low is not None and high is not None) else None
    used = tm["clock_used_by_move_15"]
    budget = None if used is None else (100.0 if used <= 25 else clamp(100 - (used - 25) * 100 / 35))
    flag = tm["flag_loss_pct"] if b.timed_games else None
    mg_bl = ph["middlegame"]["blunders_per_100"]

    comps = {
        "opening": [
            _c("clean_opening_pct", pct(b.clean_openings, g), pct(b.clean_openings, g), 0.4),
            _c("win_at_middlegame", mid_win, None if mid_win is None else clamp(50 + 2.5 * (mid_win - 50)), 0.3),
            _c("post_book_accuracy", b.post_book.get(), b.post_book.get(), 0.3)],
        "tactics": [
            _c("awareness_pct", tac["awareness"]["pct"], tac["awareness"]["pct"], 0.4),
            _c("allowed_per_100_moves", per100moves("allowed_tactic"), _inv(per100moves("allowed_tactic"), 12.5), 0.3),
            _c("missed_per_100_moves", per100moves("missed_tactic"), _inv(per100moves("missed_tactic"), 12.5), 0.3)],
        "middlegame": [
            _c("middlegame_accuracy", ph["middlegame"]["accuracy"], ph["middlegame"]["accuracy"], 0.6),
            _c("middlegame_blunders_per_100", mg_bl, _inv(mg_bl, 100 / 6), 0.4)],
        "endgame": [
            _c("endgame_accuracy", eg["accuracy"], eg["accuracy"], 0.5),
            _c("endgame_conversion_pct", eg["endgame_conversion"]["rate"], eg["endgame_conversion"]["rate"], 0.25),
            _c("endgame_save_pct", eg["endgame_saves"]["rate"], eg["endgame_saves"]["rate"], 0.25)],
        "advantage_capitalization": [
            _c("conversion_pct", eg["conversion"]["rate"], eg["conversion"]["rate"], 1.0)],
        "resourcefulness": [
            _c("save_pct", eg["saves"]["rate"], eg["saves"]["rate"], 1.0)],
        "time_management": [
            _c("pressure_blunder_gap_per_100", pressure, _inv(pressure, 10), 0.4),
            _c("flag_loss_pct", flag, _inv(flag, 100 / 30), 0.3),
            _c("clock_used_by_move_15_pct", used, budget, 0.3)],
    }
    samples = {"opening": g, "tactics": tac["awareness"]["opportunities"],
               "middlegame": ph["middlegame"]["moves"], "endgame": eg["games"],
               "advantage_capitalization": eg["conversion"]["reached_winning"],
               "resourcefulness": eg["saves"]["reached_losing"],
               "time_management": b.timed_games}
    areas = []
    for a in AREAS:
        score = _score(comps[a])
        base = baseline["skills"].get(a)
        vs = rnd(score - base) if (source == "table" and score is not None and base is not None) else None
        areas.append({"area": a, "score": score, "components": comps[a], "sample": samples[a],
                      "baseline": rnd(base) if source == "table" else None, "vs_baseline": vs})
    return {"rating": ov["rating"], "rating_band": band, "baseline_source": source, "areas": areas}

