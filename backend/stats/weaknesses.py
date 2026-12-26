"""Weakness ranking (PLAN.md §7.3).

    priority = frequency x avg_win_lost x (user_rate / baseline_rate)

so a priority is roughly "Win% points lost per 100 games here, scaled by how much
worse than baseline you are". Per cell:

| kind            | sample (gate)                  | event / user_rate                         | frequency (per 100 games) | avg_win_lost                     | baseline_rate              |
|-----------------|--------------------------------|-------------------------------------------|---------------------------|----------------------------------|----------------------------|
| motif_missed    | missed_tactic mistakes with motif (>= 15) | those mistakes / own moves      | mistakes                  | mean `loss` of those mistakes    | rates.motif.missed_tactic  |
| motif_allowed   | same for allowed_tactic        | idem                                      | idem                      | idem                             | rates.motif.allowed_tactic |
| phase           | own moves in phase (>= 15)     | mistakes+blunders / moves                 | errors                    | mean loss per error              | rates.phase_error[phase]   |
| opening         | games in family, per colour (>= 8) | losses / games                        | games in the family       | own opening-phase Win% loss / game | player's own loss rate with that colour |
| endgame         | games of that type (>= 15)     | endgame errors / endgame moves            | errors                    | mean loss per error              | rates.endgame_error[type]  |
| time            | own moves in a clock band <= 25% (>= 15) | errors / moves                           | errors                    | mean loss per error              | rates.band_error[band]     |
| conversion      | games reaching Win% >= 75, time/abandon excluded (>= 15) | not won / reached | blown games         | mean (peak Win% - 100 x score)   | rates.blown                |

A cell is a weakness only when it has at least one event and user_rate > baseline_rate.
`ci` is the 95% Wilson interval of user_rate; `confidence` is "high" when its
lower bound is above the baseline. Values are shown in the cell's display unit
(per 100 moves, or %).
"""
import re

from .aggregate import deviation
from .skills import rate_for
from .util import mean, rnd, wilson

MIN_SAMPLE = 15
MIN_OPENING_GAMES = 8
TOP = 10
PRESSURE_BANDS = ("<=3%", "3-10%", "10-25%")   # errors with more clock left are not a time problem

ENDGAME_THEMES = {"pawn": "pawnEndgame", "rook": "rookEndgame", "queen": "queenEndgame",
                  "bishop": "bishopEndgame", "same-colored bishops": "bishopEndgame",
                  "opposite-colored bishops": "bishopEndgame", "knight": "knightEndgame",
                  "queen + rook": "queenRookEndgame"}
PHASE_THEMES = {"opening": "opening", "middlegame": "middlegame", "endgame": "endgame"}


def human(theme):
    return re.sub(r"(?<!^)(?=[A-Z])", " ", theme).lower()


def _cell(kind, id_, title, detail, metric, events, n, base_rate, freq, avg, sample, evidence, drill,
          scale=100.0):
    rate = events / n
    if events <= 0 or not base_rate or rate <= base_rate:
        return None
    ci = wilson(events, n)
    return {"id": id_, "kind": kind, "title": title, "detail": detail, "metric": metric,
            "value": rnd(rate * scale, 2), "baseline": rnd(base_rate * scale, 2),
            "ci": [rnd(ci[0] * scale, 2), rnd(ci[1] * scale, 2)],
            "confidence": "high" if ci[0] > base_rate else "medium",
            "sample": sample, "frequency": rnd(freq, 2), "avg_win_lost": rnd(avg, 2),
            "priority": rnd(freq * avg * rate / base_rate, 1),
            "evidence": evidence, "drill": drill}


def weaknesses(b, sec, baseline, top=TOP):
    rates = baseline["rates"]
    g, moves = b.games, b.moves
    if not g:
        return []
    per_game = 100.0 / g
    out = []

    for kind, label, verb in (("missed_tactic", "motif_missed", "Missed"), ("allowed_tactic", "motif_allowed", "Allowed")):
        for t, c in b.motifs[kind].items():
            if c["n"] < MIN_SAMPLE or not moves:
                continue
            title = f"{verb} {human(t)} tactics"
            out.append(_cell(
                label, f"{label}:{t}", title,
                f"{c['n']} {kind.replace('_', ' ')} mistakes tagged {human(t)} in {g} games "
                f"(avg {mean(c['loss'], c['n'])} Win% lost each).",
                "per 100 moves", c["n"], moves, rate_for(rates["motif"][kind], t),
                c["n"] * per_game, c["loss"] / c["n"], c["n"], c["examples"].items(),
                {"type": "motif", "motif": t, "kind": kind, "theme": t,
                 "practice": {"motif": t, "kind": kind}}))

    for p, cell in sec["phases"].items():
        if p == "trend":
            continue
        c = b.ph_moves[p]
        events = c["mistake"] + c["blunder"]
        if c["moves"] < MIN_SAMPLE or not events:
            continue
        out.append(_cell(
            "phase", f"phase:{p}", f"{p.capitalize()} errors",
            f"{cell['errors_per_100']} mistakes+blunders per 100 moves in the {p} over {c['moves']} moves.",
            "errors per 100 moves", events, c["moves"], rates["phase_error"].get(p),
            events * per_game, b.ph_err_loss[p] / events, c["moves"], b.ph_examples[p].items(),
            {"type": "phase", "phase": p, "theme": PHASE_THEMES[p], "practice": {"phase": p}}))

    for col in ("white", "black"):
        cg = b.color_games[col]
        if not cg:
            continue
        base = max(0.05, b.color_losses[col] / cg)
        for fam, o in b.op_family[col].items():
            if o.games < MIN_OPENING_GAMES:
                continue
            dev = deviation(o.dev)
            win = o.win.get()
            detail = (f"{o.l} losses in {o.games} games as {col} (score "
                      f"{rnd(100 * (o.w + 0.5 * o.d) / o.games)}%)"
                      + (f"; mean Win% at middlegame start {win}" if win is not None else "") + ".")
            out.append(_cell(
                "opening", f"opening:{col}:{fam}", f"{fam} as {col}", detail, "loss %",
                o.l, o.games, base, o.games * per_game, max(1.0, o.loss_sum / o.games), o.games,
                list(o.examples),
                {"type": "opening", "color": col, "family": fam, "deviation": dev, "games": list(o.examples)}))

    for t, e in b.eg.items():
        if e["games"] < MIN_SAMPLE or not e["errors"] or not e["moves"]:
            continue
        out.append(_cell(
            "endgame", f"endgame:{t}", f"{t.capitalize()} endgames",
            f"{e['errors']} mistakes+blunders in {e['moves']} endgame moves over {e['games']} {t} endgames "
            f"(conversion {e['conv']}/{e['rw']}, saves {e['saved']}/{e['rl']}).",
            "errors per 100 moves", e["errors"], e["moves"], rate_for(rates["endgame_error"], t),
            e["errors"] * per_game, e["err_loss"] / e["errors"], e["games"], e["examples"].items(),
            {"type": "endgame", "endgame_type": t, "theme": ENDGAME_THEMES.get(t, "endgame"),
             "url": "https://lichess.org/practice"}))

    for band in PRESSURE_BANDS:
        c = b.bands[band]
        if c["moves"] < MIN_SAMPLE or not c["errors"]:
            continue
        out.append(_cell(
            "time", f"time:{band}", f"Errors with {band} of the clock left",
            f"{c['errors']} mistakes+blunders in {c['moves']} moves played with {band} of the clock left.",
            "errors per 100 moves", c["errors"], c["moves"], rates["band_error"].get(band),
            c["errors"] * per_game, c["err_loss"] / c["errors"], c["moves"], b.band_examples[band].items(),
            {"type": "time", "band": band}))

    reached, won = b.conv["reached_winning"], b.conv["won"]
    if reached >= MIN_SAMPLE:
        blown = reached - won
        out.append(_cell(
            "conversion", "conversion", "Converting winning positions",
            f"Won {won} of {reached} games after reaching a winning position (Win% >= 75).",
            "blown %", blown, reached, rates["blown"], blown * per_game,
            b.blown_cost.get(2) or 50.0, reached, [x["game_id"] for x in b.blown[:5]],
            {"type": "conversion", "games": [x["game_id"] for x in b.blown[:5]]}))

    out = [w for w in out if w]
    out.sort(key=lambda w: (-w["priority"], w["id"]))
    return out[:top]
