"""Recompute `player_stats` for one chess account (PLAN.md §7, §8, §9.5).

    stats_player_job(db, job, ctx)        # worker handler, payload {player_id}
    compute_player_stats(db, player_id)   # -> the stored doc

Reads the player's analysed games (newest first, projected), their `game_moves`
in batches of BATCH games, and the player's `mistakes`. Only the player's own
moves are counted, except awareness/luck, which look at the opponent's moves.
Everything is computed once per time class and for "all"; the API just picks one.

Stored document
---------------
    { _id: player_id, stats_version, computed_at, games_analysed,
      games_by_time_class: {all, bullet, blitz, rapid, daily},
      overview: {<tc>: Overview}, openings: {<tc>: Openings}, phases: {<tc>: Phases},
      endgames: {<tc>: Endgames}, time: {<tc>: Time}, tactics: {<tc>: Tactics},
      skills: {<tc>: Skills}, weaknesses: {<tc>: [Weakness]}, plan: {<tc>: Plan} }
    <tc> in "all", "bullet", "blitz", "rapid", "daily". Every <tc> key is always present;
    an empty bucket renders zeros / [] / None, never NaN.

Accuracy and Win% values are 0..100 with 1 decimal; rates "per_100" have 2.
"Months" are "YYYY-MM" (UTC) in ascending order.

GameBrief = {game_id, url, end_time, color, result: "win"|"draw"|"loss", accuracy,
             opponent: {username, rating}, opening: family}

Overview = {games, wins, draws, losses, score_pct, accuracy, opponent_accuracy,
            rating (latest game's rating for the player),
            accuracy_trend: [{month, games, accuracy}],
            rating_trend: [{month, rating (last game of the month), min, max}],
            label_counts: {best: n, blunder: n, ...}, moves,
            inaccuracies_per_100, mistakes_per_100, blunders_per_100,
            best_games: [GameBrief] (top 5 by accuracy), worst_games: [GameBrief],
            chesscom_accuracy: {games, ours, chesscom, mean_diff (ours - chess.com), correlation}}

Openings = {white: OpeningSide, black: OpeningSide}
  OpeningSide = {games, family: [OpeningEntry] (n >= 3), variation: [OpeningEntry] (n >= 2, top 100)}
  sorted by games desc.
  OpeningEntry = {family, variation? , eco (most common), games, wins, draws, losses, score_pct,
                  accuracy (whole game), opening_accuracy, post_book_accuracy,
                  eval_at_middlegame: {cp (player POV, clamped ±1000), win (player Win%)},
                  opening_errors_per_game (own mistakes+blunders in the opening phase),
                  deviation: {line (SANs up to and including the exit move), san, move_number,
                              color, fen (before the move), count} | None
                              (most common move with which the PLAYER left book),
                  example_games: [game_id x3] (most recent)}

Phases = {opening|middlegame|endgame: {accuracy (over games that reached it), reached,
                                      ended_here, ended_pct, moves, inaccuracies_per_100,
                                      mistakes_per_100, blunders_per_100, errors_per_100
                                      (mistakes+blunders), examples: [mistake_id x3]},
          trend: [{month, opening, middlegame, endgame}]}
  A game the Divider never split counts as an opening-only game (opening accuracy = game accuracy).

Endgames = {games, accuracy,
            types: [{type, games, wins, draws, losses, score_pct, accuracy (endgame phase), moves,
                     errors_per_100, conversion: {reached_winning, won, rate},
                     saves: {reached_losing, saved, rate}, examples: [mistake_id]}],
            conversion: {reached_winning, won, rate, excluded_time_terminations},
            saves: {reached_losing, saved, rate, excluded_time_terminations},
            endgame_conversion: {reached_winning, won, rate},   # reached inside the endgame
            endgame_saves: {reached_losing, saved, rate},
            blown_games: [GameBrief + {termination, max_win, worst_ply}] (max 20, newest first),
            blown_on_time: [same] (timeout / abandoned / timevsinsufficient; not in the rates)}
  Whole-game conversion/saves use `analysis.peaks.<color>.reached_winning/losing`
  (Win% >= 75 / <= 25 after two consecutive own moves); the endgame versions apply
  the same rule to plies >= `phases.end_ply`. Rates are %.

Time = {bands: [{band: "<=3%"|"3-10%"|"10-25%"|"25-50%"|">=50%", moves, errors_per_100,
                 blunders_per_100, accuracy (mean move accuracy)}],
        games_with_clock, flag_losses, flag_loss_pct (termination timeout and player lost, % of games),
        move_time_by_phase: {opening, middlegame, endgame} (seconds),
        clock_used_by_move_15 (100 - clock_pct at the player's 15th move, mean %),
        clock_used_by_move_15_games, main_time_control}

Tactics = {awareness: {opportunities, punished, pct}   # opponent mistake/blunder -> my reply has no judgement
           luck: {own_errors, unpunished, pct},         # my mistake/blunder -> their reply has a judgement
           missed: [Motif], allowed: [Motif],           # from mistakes kind missed_tactic / allowed_tactic
           kinds: {missed_tactic|allowed_tactic|positional: {count, per_100_games, avg_loss}},
           hanging_piece_blunders: {count, per_100_games, examples: [mistake_id]},
           mined_mistakes}
  Motif = {motif, count, per_100_games, avg_loss, examples: [mistake_id x3 by loss]}

Skills = see `skills.py`: {rating, rating_band, baseline_source: "table"|"default",
         areas: [{area, score, components: [{name, value, score, weight}], sample, baseline, vs_baseline}]}

Weakness = see `weaknesses.py`: {id, kind, title, detail, metric, value, baseline, ci, confidence,
           sample, frequency, avg_win_lost, priority, evidence: [mistake_id|game_id], drill} (top 10)

Plan = see `plan.py`: {week_of, rating, items: [{weakness_id, title, theme?, own_filter?,
       daily: {own_puzzles, themed_puzzles, drills: [str]}, links: [{label, url}], puzzles?, deviation?}]}

Evidence and example mistake ids are "<game_id>:<ply>" built from `game_moves`; they
match `mistakes._id` when that move was mined.
"""
import datetime as dt

from .aggregate import Bucket, game_facts
from .plan import build_plan
from .skills import get_baseline, skills
from .util import Avg
from .weaknesses import weaknesses


STATS_VERSION = 1
BATCH = 100
TIME_CLASSES = ("bullet", "blitz", "rapid", "daily")
BUCKETS = ("all",) + TIME_CLASSES
SECTIONS = ("overview", "openings", "phases", "endgames", "time", "tactics", "skills", "weaknesses", "plan")

GAME_FIELDS = ["url", "end_time", "time_class", "time_control", "result", "chesscom_accuracies",
               "white.player_id", "white.username", "white.rating",
               "black.player_id", "black.username", "black.rating",
               "analysis.accuracy", "analysis.post_book_accuracy", "analysis.phases", "analysis.opening",
               "analysis.book_exit_ply", "analysis.left_book_by", "analysis.eval_at_middlegame",
               "analysis.endgame", "analysis.peaks", "analysis.counts", "analysis.analysed_at"]
MOVE_FIELDS = ["ply", "color", "san", "loss", "accuracy", "judgement", "phase", "clock_pct", "move_time",
               "win_after"]
MISTAKE_FIELDS = ["game_id", "kind", "motifs", "loss", "judgement"]


# Bump when game_facts() output changes: every cached `game_facts` doc is rebuilt once.
FACTS_VERSION = 1
FINGERPRINT_FIELDS = ["end_time", "time_class", "white.player_id", "analysis.analysed_at", "chesscom_accuracies"]


def games_query(player_id):
    return {"$or": [{"white.player_id": player_id}, {"black.player_id": player_id}],
            "analysis_state.status": "done"}


def color_of(g, player_id):
    return "white" if (g.get("white") or {}).get("player_id") == player_id else "black"


def _fingerprint(g, color):
    """Everything a game's facts depend on that can change after import."""
    return {"v": FACTS_VERSION, "at": (g.get("analysis") or {}).get("analysed_at"),
            "cc": (g.get("chesscom_accuracies") or {}).get(color)}


def _encode(f):
    """game_facts() output -> BSON-safe dict (Avg objects become {s, n})."""
    out = dict(f)
    out["phase_moves"] = {p: {**cell, "mt": {"s": cell["mt"].s, "n": cell["mt"].n}}
                          for p, cell in f["phase_moves"].items()}
    out["errors"] = [list(e) for e in f["errors"]]
    return out


def _decode(doc):
    f = dict(doc)
    pm = {}
    for p, cell in doc["phase_moves"].items():
        mt = Avg()
        mt.s, mt.n = cell["mt"]["s"], cell["mt"]["n"]
        pm[p] = {**cell, "mt": mt}
    f["phase_moves"] = pm
    f["errors"] = [tuple(e) for e in doc["errors"]]
    return f


def _build_facts(db, player_id, games):
    """Compute and cache facts for `games` (full docs), reading their `game_moves` once."""
    proj = {f"moves.{f}": 1 for f in MOVE_FIELDS}
    moves = {d["_id"]: d.get("moves") or []
             for d in db.game_moves.find({"_id": {"$in": [g["_id"] for g in games]}}, proj)}
    out = {}
    for g in games:
        color = color_of(g, player_id)
        f = game_facts(g, color, moves.get(g["_id"], []))
        db.game_facts.replace_one({"_id": f"{player_id}|{g['_id']}"}, {
            "player_id": player_id, "game_id": g["_id"], "fp": _fingerprint(g, color),
            "facts": _encode(f)}, upsert=True)
        out[g["_id"]] = f
    return out


def iter_facts(db, player_id, batch=BATCH):
    """Yield (game_summary, facts) newest first.

    Facts are cached per (player, game) in `game_facts`, so a recompute reads only
    small docs; `game_moves` (~38 KB per game) is read once per game, when the game
    is new or re-analysed (fingerprint changed). Without this, every refresh during
    an import re-read the player's whole history.
    """
    games = list(db.games.find(games_query(player_id), {f: 1 for f in FINGERPRINT_FIELDS})
                 .sort("end_time", -1))
    cached = {d["game_id"]: d for d in db.game_facts.find({"player_id": player_id})}
    facts, todo = {}, []
    for g in games:
        d = cached.get(g["_id"])
        if d is not None and d.get("fp") == _fingerprint(g, color_of(g, player_id)):
            facts[g["_id"]] = _decode(d["facts"])
        else:
            todo.append(g["_id"])
    for i in range(0, len(todo), batch):
        ids = todo[i:i + batch]
        full = list(db.games.find({"_id": {"$in": ids}}, {f: 1 for f in GAME_FIELDS}))
        facts.update(_build_facts(db, player_id, full))
    for g in games:
        if g["_id"] in facts:
            yield g, facts[g["_id"]]


def compute_player_stats(db, player_id, write=True, today=None):
    buckets = {k: Bucket(k) for k in BUCKETS}
    game_tc = {}
    newest = None
    for g, f in iter_facts(db, player_id):
        tc = g.get("time_class")
        game_tc[g["_id"]] = tc
        buckets["all"].add_game(f)
        if tc in buckets:
            buckets[tc].add_game(f)
        at = (g.get("analysis") or {}).get("analysed_at")
        if isinstance(at, dt.datetime) and (newest is None or at > newest):
            newest = at

    for m in db.mistakes.find({"player_id": player_id}, {f: 1 for f in MISTAKE_FIELDS}):
        if m.get("game_id") not in game_tc:
            continue   # game not (or no longer) analysed
        buckets["all"].add_mistake(m)
        tc = game_tc[m["game_id"]]
        if tc in buckets:
            buckets[tc].add_mistake(m)

    doc = {"_id": player_id, "stats_version": STATS_VERSION,
           "computed_at": dt.datetime.now(dt.timezone.utc), "latest_analysed_at": newest,
           "games_analysed": buckets["all"].games,
           "games_by_time_class": {k: b.games for k, b in buckets.items()}}
    for s in SECTIONS:
        doc[s] = {}
    puzzle_cache = {}
    for k, b in buckets.items():
        sec = b.sections()
        base, source, band = get_baseline(b.latest_rating, None if k == "all" else k)
        sec["skills"] = skills(b, sec, base, source, band)
        sec["weaknesses"] = weaknesses(b, sec, base)
        sec["plan"] = build_plan(sec["weaknesses"], b.latest_rating, sec["time"]["main_time_control"],
                                 sec["time"]["clock_used_by_move_15"], puzzle_cache, today)
        for s in SECTIONS:
            doc[s][k] = sec[s]
    if write:
        db.player_stats.replace_one({"_id": player_id}, doc, upsert=True)
    return doc


def stats_player_job(db, job, ctx):
    pid = (job.get("payload") or {}).get("player_id")
    if not pid:
        raise ValueError("stats_player job without player_id")
    doc = compute_player_stats(db, pid)
    return {"games_analysed": doc["games_analysed"]}
