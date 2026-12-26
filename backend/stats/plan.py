"""Weekly study plan from the top weaknesses (PLAN.md §8).

Daily quotas follow the plan's example (about 10 own-game cards, 10 themed
puzzles, 1 drill). Links are `{label, url}`; app-relative URLs start with "/".
Themed puzzles link to public Lichess training pages; if `config.PUZZLE_DB_PATH`
points at the Lichess puzzle CSV (.csv or .csv.zst), a few matching puzzles near
the player's rating are sampled into `puzzles`. That file is optional.
"""
import csv
import datetime as dt
import io
import logging
import os
from urllib.parse import urlencode

from .. import config
from ..analysis.clocks import parse_time_control

log = logging.getLogger(__name__)

PLAN_SIZE = 3
OWN_PUZZLES, THEMED_PUZZLES = 10, 10
PUZZLE_RATING_WINDOW = 150
PUZZLE_MIN_POPULARITY = 80
PUZZLE_SAMPLE = 10
PUZZLE_MAX_SCAN = 500_000   # rows; bounds the cost of a stats run
LICHESS_PRACTICE = "https://lichess.org/practice"


def theme_url(theme):
    return f"https://lichess.org/training/{theme}"


def _practice(params):
    return "/practice?" + urlencode(params) if params else "/practice"


def _open_csv(path):
    if path.endswith(".zst"):
        import zstandard
        fh = open(path, "rb")
        return io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(fh), encoding="utf-8")
    return open(path, encoding="utf-8", newline="")


def sample_puzzles(path, themes, rating, n=PUZZLE_SAMPLE, max_scan=PUZZLE_MAX_SCAN):
    """{theme: [puzzle]} for puzzles tagged with each theme within ±150 of `rating`.

    Takes the first matches in file order (the dump is not sorted by theme or
    rating). Any problem reading the file returns {} rather than failing.
    """
    themes = set(t for t in themes if t)
    if not path or not themes or not os.path.exists(path):
        return {}
    out = {t: [] for t in themes}
    lo, hi = (rating - PUZZLE_RATING_WINDOW, rating + PUZZLE_RATING_WINDOW) if rating else (0, 10_000)
    try:
        with _open_csv(path) as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                if i >= max_scan or all(len(v) >= n for v in out.values()):
                    break
                try:
                    r, pop = int(row["Rating"]), int(row["Popularity"])
                except (KeyError, ValueError):
                    continue
                if not lo <= r <= hi or pop < PUZZLE_MIN_POPULARITY:
                    continue
                tags = set((row.get("Themes") or "").split())
                for t in themes & tags:
                    if len(out[t]) < n:
                        out[t].append({"id": row["PuzzleId"], "fen": row["FEN"], "moves": row["Moves"].split(),
                                       "rating": r, "themes": sorted(tags),
                                       "url": f"https://lichess.org/training/{row['PuzzleId']}"})
    except Exception:  # optional data source; never break stats over it
        log.exception("puzzle sampling failed")
        return {}
    return out


def _time_advice(main_tc, used15):
    base, inc = parse_time_control(main_tc)
    tips = []
    if base:
        per_move = round(0.25 * base / 15 + (inc or 0), 1)
        tips.append(f"In {main_tc} games, spend at most 25% of your clock ({round(0.25 * base)}s) on moves 1-15: "
                    f"about {per_move}s per move.")
        tips.append(f"Keep a reserve of at least {round(0.1 * base)}s (10%) for the last phase; below it, "
                    "play safe, simple moves.")
    else:
        tips.append("Budget at most 25% of your clock for the first 15 moves.")
    if used15 is not None:
        tips.append(f"You currently use {used15}% of your clock by move 15.")
    tips.append("Do one timed puzzle set a day to speed up pattern recognition.")
    tips.append("Play some longer time controls for practice.")
    return tips


def _item(w, ctx):
    d = w.get("drill") or {}
    t = d.get("type")
    item = {"weakness_id": w["id"], "title": w["title"],
            "daily": {"own_puzzles": OWN_PUZZLES, "themed_puzzles": THEMED_PUZZLES, "drills": []}, "links": []}
    daily, links = item["daily"], item["links"]
    theme = d.get("theme")

    if t == "motif":
        own = {"motif": d["motif"], "kind": d["kind"]}
        daily["drills"].append(f"Solve your own {d['motif']} positions until the deck is empty.")
        links.append({"label": "Your positions", "url": _practice(own)})
        item["own_filter"] = own
    elif t == "phase":
        own = {"phase": d["phase"]}
        if d["phase"] == "middlegame":
            own["kind"] = "positional"
            daily["drills"].append("Review one key moment from a recent game before playing.")
        elif d["phase"] == "endgame":
            daily["drills"].append("One Lichess Practice endgame lesson.")
            links.append({"label": "Lichess Practice", "url": LICHESS_PRACTICE})
        else:
            daily["drills"].append("Replay the first 10 moves of your last loss and find where you left theory.")
        links.append({"label": "Your positions", "url": _practice(own)})
        item["own_filter"] = own
    elif t == "opening":
        daily["own_puzzles"], daily["themed_puzzles"] = 5, 0
        theme = None
        dev = d.get("deviation")
        if dev:
            mv = f"{dev['move_number']}{'.' if dev['color'] == 'white' else '...'}{dev['san']}"
            daily["drills"].append(f"Your most common way out of book is {mv} ({dev['count']}x, line: {dev['line']}). "
                                   "Look up the main continuation and drill it.")
        daily["drills"].append("Review these games: " + ", ".join(d.get("games") or []))
        own = {"opening": d["family"], "color": d["color"]}
        item["own_filter"] = own
        item["deviation"] = dev
        links.append({"label": "Your positions", "url": _practice(own)})
        for gid in d.get("games") or []:
            links.append({"label": f"Game {gid}", "url": f"/games/{gid}"})
    elif t == "endgame":
        daily["drills"].append(f"One Lichess Practice lesson on {d['endgame_type']} endgames.")
        daily["drills"].append("Play out one of your own endgame positions against the engine.")
        links.append({"label": "Lichess Practice", "url": LICHESS_PRACTICE})
        item["own_filter"] = {"phase": "endgame"}
        links.append({"label": "Your positions", "url": _practice(item["own_filter"])})
    elif t == "time":
        daily["own_puzzles"] = 5
        theme = None
        daily["drills"].extend(_time_advice(ctx.get("main_time_control"), ctx.get("used15")))
        links.append({"label": "Puzzle Storm (timed)", "url": "https://lichess.org/storm"})
    elif t == "conversion":
        theme = "advantage"
        daily["drills"].append("Replay one blown game from the winning position against the engine and win it.")
        for gid in d.get("games") or []:
            links.append({"label": f"Blown game {gid}", "url": f"/games/{gid}"})
    if theme:
        item["theme"] = theme
        links.append({"label": f"Lichess {theme} puzzles", "url": theme_url(theme)})
        if ctx.get("puzzles", {}).get(theme):
            item["puzzles"] = ctx["puzzles"][theme]
    elif t != "time":   # time: the themed quota is spent on timed puzzles (Storm)
        daily["themed_puzzles"] = 0
    return item


def build_plan(weaknesses, rating, main_time_control=None, used15=None, puzzle_cache=None, today=None):
    top = list(weaknesses[:PLAN_SIZE])
    themes = []
    for w in top:
        d = w.get("drill") or {}
        th = "advantage" if d.get("type") == "conversion" else d.get("theme")
        if th and d.get("type") not in ("opening", "time"):
            themes.append(th)
    puzzles = {}
    if config.PUZZLE_DB_PATH and themes:
        key = (tuple(sorted(set(themes))), int(rating) // 50 if rating else None)
        if puzzle_cache is not None and key in puzzle_cache:
            puzzles = puzzle_cache[key]
        else:
            puzzles = sample_puzzles(config.PUZZLE_DB_PATH, themes, rating)
            if puzzle_cache is not None:
                puzzle_cache[key] = puzzles
    ctx = {"main_time_control": main_time_control, "used15": used15, "puzzles": puzzles}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    monday = today - dt.timedelta(days=today.weekday())
    return {"week_of": monday.isoformat(), "rating": rating, "items": [_item(w, ctx) for w in top]}
