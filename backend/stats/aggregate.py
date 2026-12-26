"""Single-pass accumulation of a player's games into stats sections.

`game_facts(game, color, rows)` reduces one analysed game (plus its `game_moves`
rows) to the small, player-POV numbers the stats need. A `Bucket` (one per
time class, plus "all") sums those facts and `mistakes` docs, and `sections()`
renders overview / openings / phases / endgames / time / tactics. Shapes are
documented in `compute.py`.
"""
import datetime as dt
from collections import Counter, defaultdict

import chess

from ..analysis.clocks import clock_band
from ..analysis.winpct import win_pct
from .util import Avg, TopN, clamp, mean, pct, per100, rnd

PHASES = ("opening", "middlegame", "endgame")
BANDS = ("<=3%", "3-10%", "10-25%", "25-50%", ">=50%")
ERRORS = ("mistake", "blunder")
TIME_TERMS = {"timeout", "abandoned", "timevsinsufficient"}
WINNING, LOSING = 75.0, 25.0
CP_CLAMP = 1000
MIN_FAMILY_GAMES = 3
MIN_VARIATION_GAMES = 2
MAX_VARIATIONS = 100
MAX_BLOWN = 20


def other(color):
    return "black" if color == "white" else "white"


def month_of(t):
    return t.strftime("%Y-%m") if isinstance(t, dt.datetime) else None


def _reached(rows, color, test):
    """Same rule as analysis.game: `test(win)` after two consecutive own moves."""
    streak = 0
    for r in rows:
        if r.get("color") != color:
            continue
        w = r.get("win_after")
        streak = streak + 1 if test(50.0 if w is None else w) else 0
        if streak >= 2:
            return True
    return False


def game_facts(g, color, rows):
    """Everything the buckets need from one game, from `color`'s point of view."""
    a = g.get("analysis") or {}
    opp = other(color)
    gid = g["_id"]
    winner = (g.get("result") or {}).get("winner")
    score = 1.0 if winner == color else 0.5 if winner is None else 0.0
    term = (g.get("result") or {}).get("termination")
    phases = a.get("phases") or {}
    pacc = phases.get("accuracy") or {}
    middle, end = phases.get("middle_ply"), phases.get("end_ply")
    rows = sorted(rows or [], key=lambda r: r.get("ply", 0))
    mine = [r for r in rows if r.get("color") == color]

    f = {
        "id": gid, "url": g.get("url"), "end_time": g.get("end_time"), "month": month_of(g.get("end_time")),
        "time_control": g.get("time_control"), "color": color,
        "opponent": {"username": (g.get(opp) or {}).get("username"), "rating": (g.get(opp) or {}).get("rating")},
        "rating": (g.get(color) or {}).get("rating"),
        "score": score, "result": "win" if score == 1 else "draw" if score == 0.5 else "loss",
        "termination": term,
        "accuracy": (a.get("accuracy") or {}).get(color),
        "opp_accuracy": (a.get("accuracy") or {}).get(opp),
        "chesscom_accuracy": (g.get("chesscom_accuracies") or {}).get(color),
        "label_counts": dict((a.get("counts") or {}).get(color) or {}),
        "post_book_accuracy": (a.get("post_book_accuracy") or {}).get(color),
    }

    op = a.get("opening") or {}
    f["opening"] = {"family": op.get("family") or op.get("name") or "Unknown",
                    "variation": op.get("variation") or "", "eco": op.get("eco"), "name": op.get("name")}
    cp = a.get("eval_at_middlegame")
    if cp is not None:
        cp = max(-CP_CLAMP, min(CP_CLAMP, cp if color == "white" else -cp))
        f["mid_cp"], f["mid_win"] = cp, win_pct(cp)
    else:
        f["mid_cp"] = f["mid_win"] = None

    # Phase accuracy. A game the Divider never split is all opening.
    f["phase_acc"] = {p: (pacc.get(p) or {}).get(color) for p in PHASES if p in pacc}
    if middle is None and "opening" not in f["phase_acc"]:
        f["phase_acc"]["opening"] = f["accuracy"]
    f["ended_in"] = rows[-1].get("phase") if rows else ("endgame" if end else "middlegame" if middle else "opening")

    # Per-move aggregation over the player's own moves.
    ph = {p: {"moves": 0, "inaccuracy": 0, "mistake": 0, "blunder": 0, "err_loss": 0.0,
              "mt": Avg()} for p in PHASES}
    bands = {}
    judg = Counter()
    errors = []   # (loss, mistake_id, phase, band) for mistakes/blunders
    for r in mine:
        p = r.get("phase") if r.get("phase") in ph else "middlegame"
        j = r.get("judgement")
        loss = r.get("loss") or 0.0
        cell = ph[p]
        cell["moves"] += 1
        cell["mt"].add(r.get("move_time"))
        band = clock_band(r.get("clock_pct"))
        if j:
            judg[j] += 1
            cell[j] += 1
        if band:
            b = bands.setdefault(band, {"moves": 0, "errors": 0, "blunders": 0, "acc": 0.0, "acc_n": 0,
                                        "err_loss": 0.0})
            b["moves"] += 1
            if r.get("accuracy") is not None:
                b["acc"] += r["accuracy"]
                b["acc_n"] += 1
        if j in ERRORS:
            cell["err_loss"] += loss
            errors.append((loss, f"{gid}:{r.get('ply')}", p, band))
            if band:
                bands[band]["errors"] += 1
                bands[band]["err_loss"] += loss
                bands[band]["blunders"] += j == "blunder"
    f["moves"] = len(mine)
    f["judgements"] = dict(judg)
    f["phase_moves"] = ph
    f["bands"] = bands
    f["errors"] = errors
    f["opening_errors"] = ph["opening"]["mistake"] + ph["opening"]["blunder"]
    f["opening_loss"] = sum(r.get("loss") or 0 for r in mine if r.get("phase") == "opening")
    f["clean_opening"] = f["opening_errors"] == 0
    f["worst_ply"] = max(mine, key=lambda r: r.get("loss") or 0).get("ply") if mine else None

    # Where the player left book (only if it was them).
    f["deviation"] = None
    exit_ply = a.get("book_exit_ply")
    if a.get("left_book_by") == color and exit_ply is not None and rows and exit_ply < len(rows):
        line = [r.get("san") for r in rows[:exit_ply + 1]]
        if all(line):
            f["deviation"] = " ".join(line)

    # Clock used by the player's 15th move.
    f["used15"] = None
    if len(mine) >= 15 and mine[14].get("clock_pct") is not None:
        f["used15"] = clamp(100 - mine[14]["clock_pct"])
    f["flagged"] = term == "timeout" and score == 0.0

    # Conversion / saves (whole game from the summary; endgame-only from rows).
    pk = (a.get("peaks") or {}).get(color) or {}
    f["reached_winning"], f["reached_losing"] = bool(pk.get("reached_winning")), bool(pk.get("reached_losing"))
    f["max_win"] = pk.get("max_win")
    eg = a.get("endgame") or None
    f["endgame"] = None
    if eg and end is not None:
        eg_rows = [r for r in rows if r.get("ply", 0) >= end]
        eg_mine = [r for r in eg_rows if r.get("color") == color]
        eg_err = [r for r in eg_mine if r.get("judgement") in ERRORS]
        f["endgame"] = {"type": eg.get("type") or "unknown", "accuracy": f["phase_acc"].get("endgame"),
                        "moves": len(eg_mine), "errors": len(eg_err),
                        "err_loss": sum(r.get("loss") or 0 for r in eg_err),
                        "reached_winning": _reached(eg_rows, color, lambda w: w >= WINNING),
                        "reached_losing": _reached(eg_rows, color, lambda w: w <= LOSING)}

    # Awareness (opponent errs -> did my reply punish?) and luck (I err -> did they?).
    opp_err = punished = own_err = unpunished = 0
    for i in range(len(rows) - 1):
        r, reply = rows[i], rows[i + 1]
        if r.get("judgement") not in ERRORS or reply.get("color") == r.get("color"):
            continue
        if r.get("color") == opp:
            opp_err += 1
            punished += reply.get("judgement") is None
        elif r.get("color") == color:
            own_err += 1
            unpunished += reply.get("judgement") is not None
    f.update(opp_errors=opp_err, punished=punished, own_errors=own_err, unpunished=unpunished)
    return f


class _Opening:
    __slots__ = ("games", "w", "d", "l", "acc", "oacc", "pacc", "cp", "win", "errs", "dev", "examples",
                 "loss_sum", "eco")

    def __init__(self):
        self.games = self.w = self.d = self.l = self.errs = 0
        self.acc, self.oacc, self.pacc, self.cp, self.win = Avg(), Avg(), Avg(), Avg(), Avg()
        self.dev, self.examples, self.loss_sum, self.eco = Counter(), [], 0.0, Counter()

    def add(self, f):
        self.games += 1
        self.w += f["score"] == 1
        self.d += f["score"] == 0.5
        self.l += f["score"] == 0
        self.acc.add(f["accuracy"])
        self.oacc.add(f["phase_acc"].get("opening"))
        self.pacc.add(f["post_book_accuracy"])
        self.cp.add(f["mid_cp"])
        self.win.add(f["mid_win"])
        self.errs += f["opening_errors"]
        self.loss_sum += f["opening_loss"]
        if f["deviation"]:
            self.dev[f["deviation"]] += 1
        if f["opening"]["eco"]:
            self.eco[f["opening"]["eco"]] += 1
        if len(self.examples) < 3:
            self.examples.append(f["id"])

    def render(self, **key):
        return {**key, "games": self.games, "wins": self.w, "draws": self.d, "losses": self.l,
                "eco": self.eco.most_common(1)[0][0] if self.eco else None,
                "score_pct": pct(self.w + 0.5 * self.d, self.games),
                "accuracy": self.acc.get(), "opening_accuracy": self.oacc.get(),
                "post_book_accuracy": self.pacc.get(),
                "eval_at_middlegame": {"cp": self.cp.get(0), "win": self.win.get()},
                "opening_errors_per_game": mean(self.errs, self.games, 2),
                "deviation": deviation(self.dev),
                "example_games": list(self.examples)}


def deviation(counter):
    """Most common book exit: {line, san, fen (before the move), count} or None."""
    if not counter:
        return None
    line, n = counter.most_common(1)[0]
    sans = line.split()
    fen = None
    try:
        b = chess.Board()
        for s in sans[:-1]:
            b.push_san(s)
        fen = b.fen()
    except ValueError:
        pass
    move_no = (len(sans) + 1) // 2
    return {"line": line, "san": sans[-1], "move_number": move_no,
            "color": "white" if len(sans) % 2 else "black", "fen": fen, "count": n}


class Bucket:
    """Accumulates one time class (or "all")."""

    def __init__(self, name):
        self.name = name
        self.games = self.w = self.d = self.l = 0
        self.acc, self.opp_acc = Avg(), Avg()
        self.months = defaultdict(lambda: {"games": 0, "acc": Avg(), "rating": None, "rmin": None, "rmax": None,
                                           "phase": {p: Avg() for p in PHASES}})
        self.labels, self.judg = Counter(), Counter()
        self.moves = 0
        self.best, self.worst = TopN(5), TopN(5)
        self.cc = [0, 0.0, 0.0, 0.0, 0.0, 0.0]   # n, sx, sy, sxx, syy, sxy  (x=ours, y=chess.com)
        self.latest_rating = None
        self.time_controls = Counter()
        # openings
        self.op_family = {"white": defaultdict(_Opening), "black": defaultdict(_Opening)}
        self.op_var = {"white": defaultdict(_Opening), "black": defaultdict(_Opening)}
        self.color_games = Counter()
        self.color_losses = Counter()
        self.clean_openings = 0
        self.mid_win, self.post_book = Avg(), Avg()
        # phases
        self.ph_acc = {p: Avg() for p in PHASES}
        self.ph_ended = Counter()
        self.ph_moves = {p: Counter() for p in PHASES}
        self.ph_err_loss = Counter()
        self.ph_mt = {p: Avg() for p in PHASES}
        self.ph_examples = {p: TopN(3) for p in PHASES}
        # endgames
        self.eg = defaultdict(lambda: {"games": 0, "w": 0, "d": 0, "l": 0, "acc": Avg(), "moves": 0, "errors": 0,
                                       "err_loss": 0.0, "rw": 0, "conv": 0, "rl": 0, "saved": 0,
                                       "examples": TopN(3)})
        self.conv = Counter()   # reached_winning, won, reached_losing, saved, time_excluded_*
        self.blown, self.blown_time = [], []
        self.blown_cost = Avg()
        # time
        self.bands = {b: Counter() for b in BANDS}
        self.band_acc = {b: Avg() for b in BANDS}
        self.band_examples = {b: TopN(3) for b in BANDS}
        self.flagged = 0
        self.timed_games = 0
        self.used15 = Avg()
        # tactics
        self.opp_errors = self.punished = self.own_errors = self.unpunished = 0
        self.motifs = {"missed_tactic": defaultdict(lambda: {"n": 0, "loss": 0.0, "examples": TopN(3)}),
                       "allowed_tactic": defaultdict(lambda: {"n": 0, "loss": 0.0, "examples": TopN(3)})}
        self.kinds = Counter()
        self.kind_loss = Counter()
        self.hanging = 0
        self.hanging_examples = TopN(3)

    # -- feeding ----------------------------------------------------------------
    def add_game(self, f):
        self.games += 1
        s = f["score"]
        self.w += s == 1
        self.d += s == 0.5
        self.l += s == 0
        self.acc.add(f["accuracy"])
        self.opp_acc.add(f["opp_accuracy"])
        if self.latest_rating is None and f["rating"]:
            self.latest_rating = f["rating"]   # games arrive newest first
        if f["time_control"]:
            self.time_controls[f["time_control"]] += 1
        if f["month"]:
            m = self.months[f["month"]]
            m["games"] += 1
            m["acc"].add(f["accuracy"])
            r = f["rating"]
            if r:
                m["rating"] = m["rating"] or r
                m["rmin"] = r if m["rmin"] is None else min(m["rmin"], r)
                m["rmax"] = r if m["rmax"] is None else max(m["rmax"], r)
            for p, a in f["phase_acc"].items():
                m["phase"][p].add(a)
        self.labels.update(f["label_counts"])
        self.judg.update(f["judgements"])
        self.moves += f["moves"]
        if f["accuracy"] is not None:
            brief = self._brief(f)
            self.best.add(f["accuracy"], brief)
            self.worst.add(-f["accuracy"], brief)
            if f["chesscom_accuracy"] is not None:
                x, y = f["accuracy"], f["chesscom_accuracy"]
                c = self.cc
                c[0] += 1; c[1] += x; c[2] += y; c[3] += x * x; c[4] += y * y; c[5] += x * y  # noqa: E702

        # openings
        col, op = f["color"], f["opening"]
        self.color_games[col] += 1
        self.color_losses[col] += s == 0
        self.op_family[col][op["family"]].add(f)
        self.op_var[col][(op["family"], op["variation"])].add(f)
        self.clean_openings += f["clean_opening"]
        self.mid_win.add(f["mid_win"])
        self.post_book.add(f["post_book_accuracy"])

        # phases
        for p, a in f["phase_acc"].items():
            self.ph_acc[p].add(a)
        self.ph_ended[f["ended_in"]] += 1
        for p, cell in f["phase_moves"].items():
            for k in ("moves", "inaccuracy", "mistake", "blunder"):
                self.ph_moves[p][k] += cell[k]
            self.ph_err_loss[p] += cell["err_loss"]
            mt = cell["mt"]
            self.ph_mt[p].s += mt.s
            self.ph_mt[p].n += mt.n
        for p in f["phase_acc"]:
            self.ph_moves[p]["reached"] += 1
        for loss, mid, p, band in f["errors"]:
            self.ph_examples[p].add(loss, mid)
            if band:
                self.band_examples[band].add(loss, mid)

        # endgames
        eg = f["endgame"]
        if eg:
            e = self.eg[eg["type"]]
            e["games"] += 1
            e["w"] += s == 1
            e["d"] += s == 0.5
            e["l"] += s == 0
            e["acc"].add(eg["accuracy"])
            e["moves"] += eg["moves"]
            e["errors"] += eg["errors"]
            e["err_loss"] += eg["err_loss"]
            if eg["reached_winning"]:
                e["rw"] += 1
                e["conv"] += s == 1
            if eg["reached_losing"]:
                e["rl"] += 1
                e["saved"] += s >= 0.5
            for loss, mid, p, _ in f["errors"]:
                if p == "endgame":
                    e["examples"].add(loss, mid)
        timed = f["termination"] in TIME_TERMS
        if f["reached_winning"]:
            if timed:
                self.conv["winning_time_excluded"] += 1
                if s < 1:
                    self._push_blown(self.blown_time, f)
            else:
                self.conv["reached_winning"] += 1
                self.conv["won"] += s == 1
                if s < 1:
                    self._push_blown(self.blown, f)
                    if f["max_win"] is not None:
                        self.blown_cost.add(max(0.0, f["max_win"] - 100 * s))
        if f["reached_losing"]:
            if timed:
                self.conv["losing_time_excluded"] += 1
            else:
                self.conv["reached_losing"] += 1
                self.conv["saved"] += s >= 0.5

        # time
        for band, b in f["bands"].items():
            c = self.bands[band]
            for k in ("moves", "errors", "blunders"):
                c[k] += b[k]
            c["err_loss"] += b["err_loss"]
            self.band_acc[band].s += b["acc"]
            self.band_acc[band].n += b["acc_n"]
        if f["bands"]:
            self.timed_games += 1
        self.flagged += f["flagged"]
        self.used15.add(f["used15"])

        # tactics
        self.opp_errors += f["opp_errors"]
        self.punished += f["punished"]
        self.own_errors += f["own_errors"]
        self.unpunished += f["unpunished"]

    def add_mistake(self, m):
        kind = m.get("kind") or "positional"
        loss = m.get("loss") or 0.0
        self.kinds[kind] += 1
        self.kind_loss[kind] += loss
        motifs = m.get("motifs") or []
        if kind in self.motifs:
            for t in motifs:
                cell = self.motifs[kind][t]
                cell["n"] += 1
                cell["loss"] += loss
                cell["examples"].add(loss, m["_id"])
        if "hangingPiece" in motifs and m.get("judgement") == "blunder":
            self.hanging += 1
            self.hanging_examples.add(loss, m["_id"])

    @staticmethod
    def _brief(f):
        return {"game_id": f["id"], "url": f["url"], "end_time": f["end_time"], "color": f["color"],
                "result": f["result"], "accuracy": rnd(f["accuracy"]), "opponent": f["opponent"],
                "opening": f["opening"]["family"]}

    def _push_blown(self, lst, f):
        if len(lst) < MAX_BLOWN:
            lst.append({**self._brief(f), "termination": f["termination"], "max_win": rnd(f["max_win"]),
                        "worst_ply": f["worst_ply"]})

    # -- rendering ----------------------------------------------------------------
    def sections(self):
        return {"overview": self.overview(), "openings": self.openings(), "phases": self.phases(),
                "endgames": self.endgames(), "time": self.time(), "tactics": self.tactics()}

    def overview(self):
        months = sorted(self.months.items())
        n, sx, sy, sxx, syy, sxy = self.cc
        corr = None
        if n >= 3:
            vx, vy = n * sxx - sx * sx, n * syy - sy * sy
            if vx > 0 and vy > 0:
                corr = rnd((n * sxy - sx * sy) / (vx * vy) ** 0.5, 2)
        return {
            "games": self.games, "wins": self.w, "draws": self.d, "losses": self.l,
            "score_pct": pct(self.w + 0.5 * self.d, self.games),
            "accuracy": self.acc.get(), "opponent_accuracy": self.opp_acc.get(),
            "rating": self.latest_rating,
            "accuracy_trend": [{"month": k, "games": m["games"], "accuracy": m["acc"].get()} for k, m in months],
            "rating_trend": [{"month": k, "rating": m["rating"], "min": m["rmin"], "max": m["rmax"]}
                             for k, m in months if m["rating"]],
            "label_counts": dict(self.labels),
            "moves": self.moves,
            "inaccuracies_per_100": per100(self.judg["inaccuracy"], self.moves),
            "mistakes_per_100": per100(self.judg["mistake"], self.moves),
            "blunders_per_100": per100(self.judg["blunder"], self.moves),
            "best_games": self.best.items(), "worst_games": self.worst.items(),
            "chesscom_accuracy": {"games": n, "ours": mean(sx, n), "chesscom": mean(sy, n),
                                  "mean_diff": mean(sx - sy, n), "correlation": corr},
        }

    def openings(self):
        out = {}
        for col in ("white", "black"):
            fam = [o.render(family=k) for k, o in self.op_family[col].items() if o.games >= MIN_FAMILY_GAMES]
            var = [o.render(family=k[0], variation=k[1]) for k, o in self.op_var[col].items()
                   if o.games >= MIN_VARIATION_GAMES]
            fam.sort(key=lambda e: (-e["games"], e["family"]))
            var.sort(key=lambda e: (-e["games"], e["family"], e["variation"]))
            out[col] = {"games": self.color_games[col], "family": fam, "variation": var[:MAX_VARIATIONS]}
        return out

    def phases(self):
        out = {}
        for p in PHASES:
            c = self.ph_moves[p]
            out[p] = {"accuracy": self.ph_acc[p].get(), "reached": c["reached"],
                      "ended_here": self.ph_ended[p], "ended_pct": pct(self.ph_ended[p], self.games),
                      "moves": c["moves"],
                      "inaccuracies_per_100": per100(c["inaccuracy"], c["moves"]),
                      "mistakes_per_100": per100(c["mistake"], c["moves"]),
                      "blunders_per_100": per100(c["blunder"], c["moves"]),
                      "errors_per_100": per100(c["mistake"] + c["blunder"], c["moves"]),
                      "examples": self.ph_examples[p].items()}
        out["trend"] = [{"month": k, **{p: m["phase"][p].get() for p in PHASES}}
                        for k, m in sorted(self.months.items())]
        return out

    def endgames(self):
        types = []
        for t, e in self.eg.items():
            types.append({"type": t, "games": e["games"], "wins": e["w"], "draws": e["d"], "losses": e["l"],
                          "score_pct": pct(e["w"] + 0.5 * e["d"], e["games"]), "accuracy": e["acc"].get(),
                          "moves": e["moves"], "errors_per_100": per100(e["errors"], e["moves"]),
                          "conversion": {"reached_winning": e["rw"], "won": e["conv"], "rate": pct(e["conv"], e["rw"])},
                          "saves": {"reached_losing": e["rl"], "saved": e["saved"], "rate": pct(e["saved"], e["rl"])},
                          "examples": e["examples"].items()})
        types.sort(key=lambda e: (-e["games"], e["type"]))
        eg_rw = sum(e["rw"] for e in self.eg.values())
        eg_conv = sum(e["conv"] for e in self.eg.values())
        eg_rl = sum(e["rl"] for e in self.eg.values())
        eg_saved = sum(e["saved"] for e in self.eg.values())
        c = self.conv
        return {
            "games": sum(e["games"] for e in self.eg.values()),
            "accuracy": self.ph_acc["endgame"].get(),
            "types": types,
            "conversion": {"reached_winning": c["reached_winning"], "won": c["won"],
                           "rate": pct(c["won"], c["reached_winning"]),
                           "excluded_time_terminations": c["winning_time_excluded"]},
            "saves": {"reached_losing": c["reached_losing"], "saved": c["saved"],
                      "rate": pct(c["saved"], c["reached_losing"]),
                      "excluded_time_terminations": c["losing_time_excluded"]},
            "endgame_conversion": {"reached_winning": eg_rw, "won": eg_conv, "rate": pct(eg_conv, eg_rw)},
            "endgame_saves": {"reached_losing": eg_rl, "saved": eg_saved, "rate": pct(eg_saved, eg_rl)},
            "blown_games": list(self.blown),
            "blown_on_time": list(self.blown_time),
        }

    def time(self):
        bands = []
        for b in BANDS:
            c = self.bands[b]
            bands.append({"band": b, "moves": c["moves"], "errors_per_100": per100(c["errors"], c["moves"]),
                          "blunders_per_100": per100(c["blunders"], c["moves"]), "accuracy": self.band_acc[b].get()})
        tc = self.time_controls.most_common(1)
        return {"bands": bands, "games_with_clock": self.timed_games,
                "flag_losses": self.flagged, "flag_loss_pct": pct(self.flagged, self.games),
                "move_time_by_phase": {p: self.ph_mt[p].get() for p in PHASES},
                "clock_used_by_move_15": self.used15.get(), "clock_used_by_move_15_games": self.used15.n,
                "main_time_control": tc[0][0] if tc else None}

    def tactics(self):
        g = self.games

        def motif_list(kind):
            items = [{"motif": t, "count": c["n"], "per_100_games": per100(c["n"], g),
                      "avg_loss": mean(c["loss"], c["n"]), "examples": c["examples"].items()}
                     for t, c in self.motifs[kind].items()]
            return sorted(items, key=lambda e: (-e["count"], e["motif"]))

        return {
            "awareness": {"opportunities": self.opp_errors, "punished": self.punished,
                          "pct": pct(self.punished, self.opp_errors)},
            "luck": {"own_errors": self.own_errors, "unpunished": self.unpunished,
                     "pct": pct(self.unpunished, self.own_errors)},
            "missed": motif_list("missed_tactic"),
            "allowed": motif_list("allowed_tactic"),
            "kinds": {k: {"count": self.kinds[k], "per_100_games": per100(self.kinds[k], g),
                          "avg_loss": mean(self.kind_loss[k], self.kinds[k])}
                      for k in ("missed_tactic", "allowed_tactic", "positional")},
            "hanging_piece_blunders": {"count": self.hanging, "per_100_games": per100(self.hanging, g),
                                       "examples": self.hanging_examples.items()},
            "mined_mistakes": sum(self.kinds.values()),
        }
