# ChessMetrics v2: Implementation Plan

Goal: a user connects their Chess.com account. We import and engine-analyze **every** game they have played. We then show a career-level breakdown:
- accuracy overall, per phase, and per opening
- weak areas
- their own blunder positions, as spaced-repetition puzzles
- a concrete "what to practice / what to learn" plan

This document covers four things:
1. How the big platforms do each piece (with sources).
2. What is wrong in the current code.
3. The target design.
4. A milestone roadmap.

The background research on how Chess.com and Lichess compute accuracy and labels is in [`doc.md`](doc.md).

---

## 0. Target feature list

| Area | Feature | Industry reference |
|---|---|---|
| Account | Sign in / connect Chess.com (and optionally Lichess); verified ownership | Chess.com OAuth (gated), Lichess OAuth PKCE |
| Import | Full history import, then incremental sync of new games | Chess.com PubAPI archives |
| Per game | Eval graph, move labels, accuracy, phase split, opening name, key moments | Lichess analysis, Chess.com Game Review |
| Career | Accuracy over time / by phase / by time control / by colour | Lichess Insights, Chess.com Insights |
| Openings | Repertoire tree: games, score, accuracy, eval when leaving book, typical mistakes per line | Chess.com Insights "Openings", Aimchess "Opening" |
| Tactics | Missed vs allowed tactics by motif (fork, pin, hanging piece…) | Chess.com Insights "Tactics", Lichess puzzle tagger |
| Endgames | Accuracy per endgame type, conversion and save rates | Aimchess "Endgame", "Advantage capitalization", "Resourcefulness" |
| Time | Blunder rate vs clock left, flag losses, time spent per phase | Lichess Insights `clockPercent`, Aimchess "Time management" |
| Practice | Puzzles from the user's own mistakes, spaced repetition | Lichess "Learn from your mistakes", Aimchess "Retry mistakes", Chessable MoveTrainer |
| Plan | Ranked weaknesses, each linked to a drill (own puzzles, themed puzzles, endgame drills, opening lines) | Aimchess, Chessigma |

---

## 1. Where the project is today

Details are in the codebase audit. The short version: today ChessMetrics is a set of **offline scripts for one hard-coded user** (`jughead_iv`). Data goes into MongoDB, a read-only Flask API serves it, and a React dashboard displays it. There is no import endpoint, no analysis endpoint, no auth, and no way to add a second user.

### Critical problems (must fix regardless of new features)

| # | Problem | Where |
|---|---|---|
| 1 | Game-fetch code was deleted. It only survives in git history (`git show 43e2e2e:load_games.py`). It had no dedupe (re-runs insert duplicates), no retries, no timeouts. | `load_games.py` |
| 2 | Importing `analysis.py` **runs an analysis**. It spawns Stockfish from a hard-coded `/usr/games/stockfish`, reads `game.pgn`, analyzes it, and never quits the engine. | `analysis.py:175-178`, `:410-412` |
| 3 | `analyze_game` expects a `chess.pgn.Game`, but callers pass a PGN string, so it crashes on `game.headers`. A missing or `?` Elo also crashes it. | `analysis.py:180-182`, `runner.py:9` |
| 4 | Eval loss uses `abs()` from White's point of view. Improving your position counts as loss, and the side to move is ignored. | `analysis.py:53` |
| 5 | Mate handling ignores which side mates (`abs(mate)`). Any change between mate and non-mate costs 50,000 cp, even *finding* a mate. | `analysis.py:40-51`, `:59-73` |
| 6 | Accuracy applies Lichess constants to **centipawns** instead of Win% (`exp(-0.01*cpl)`). The mate path uses a *different* formula and *different* label thresholds. | `analysis.py:75`, `:138`, `:141-152` vs `:156-170` |
| 7 | "Brilliancy" means only-move, not sacrifice. "Great" is used for small inaccuracies. Forced moves are labelled Best. | `analysis.py:156-170` |
| 8 | Phase detection: any queenless position counts as "Endgame", and the opening is defined by move number plus rating. | `analysis.py:15-28` |
| 9 | Book detection asks whether the position *after* the move has a continuation, so the last real book move is marked non-book. Transpositions are ignored. | `analysis.py:253-268` |
| 10 | Game accuracy is a plain mean, so one blunder barely registers. Opening accuracy in `data.py` *includes* book moves scored as 100, which inflates it. | `analysis.py:315-325`, `data.py:368-375` |
| 11 | Opening names come from the Chess.com ECO URL slug, which has move suffixes, so openings fragment ("Petrovs Defense 3.d3 Nc6 4.Be2 d5"). No per-opening accuracy. | `data.py:309-324` |
| 12 | Termination mapping uses strings Chess.com never sends ("50 move rule" vs `50move`, "insufficient material" vs `insufficient`/`timevsinsufficient`). `doc['termination']` doesn't exist. | `data.py:35-57`, `:59-124`, `:161` |
| 13 | `blunder_positions_concat` includes the **opponent's** blunders. | `data.py:343-347` |
| 14 | Only rapid games are considered. `/games?name=` ignores `name` and returns the latest 5 games of *anyone*. | `data.py:16`, `server.py:95-131` |
| 15 | `POST /user` inserts arbitrary JSON with no auth. `load_dotenv()` is never called. CORS is `*`. Flask dev server. | `server.py:205-209`, `:3-15`, `:213` |
| 16 | `python-chess` is missing from `req.txt`. | `req.txt` |
| 17 | Username is hard-coded in the client in several places, plus a hard-coded default opening. | `App.jsx:67-85`, `RecentGame.jsx:2`, `Opening.jsx:5` |
| 18 | Performance: one engine process, depth 15, MultiPV 2, sequential, and book plies are analyzed too. That is about 10–30 s per game, or roughly 4–6 h for 778 games. | `analysis.py:197`, `:274` |

**Verdict:** keep the Mongo + Flask + React stack, but **rewrite the analysis core** (`analysis.py`, `data.py`) instead of patching it. Almost every number it produces is skewed by #4–#10.

---

## 2. Target architecture

```
 React SPA (router, TanStack Query, react-chessboard)
      │  HTTPS, session cookie
      ▼
 Flask API (gunicorn) ── auth, read endpoints, enqueue jobs, practice endpoints
      │                         │
      ▼                         ▼
   MongoDB  ◄──────────  Job queue (MongoDB `jobs` collection; analysis claims games directly)
   users, games,               │
   moves, evals,               ▼
   mistakes, exercises,   Workers:
   srs_cards, stats       ├─ sync_worker      (Chess.com PubAPI, serial, ETag)
                          ├─ analysis_worker  (N × Stockfish, Threads=1, eval cache)
                          ├─ mining_worker    (mistake → puzzle, motif tags, deeper search)
                          └─ stats_worker     (recompute career aggregates)
```

Design principles:
- **Never analyze inside a web request.** The API enqueues a job and the client polls `/sync/status`.
- **No Redis.** Implementation note: Redis + RQ was replaced with a MongoDB-backed queue (`backend/jobs.py`), for two reasons: RQ doesn't run on Windows, and it was one more service to operate. Engine analysis needs no queue at all, because workers atomically claim the next game from `games` (§9.3).
- **Every derived artifact carries a version.** That covers `analysis_version`, `engine_id`, and `nodes`. Bumping the algorithm re-processes only stale docs.
- **Store per-move facts once; derive everything else.** Insights are aggregations over per-move records (`game_moves`), as Lichess Insights does over its entries. **Games are shared between the two players and analysed once** (§9).
- **Idempotent upserts keyed by Chess.com `uuid`.**

---

## 3. Accounts and "login with Chess.com"

### What's actually available
- **Chess.com OAuth 2.0 + OpenID Connect exists but is gated.**
  - You apply via the form linked in the Chess.com Developer Community club ([apply form](https://forms.gle/RwGLuZkwDysCj2GV7), [announcement](https://www.chess.com/blog/CHESScom/chess-com-oauth-login-connected-board-application), [guide thread](https://www.chess.com/clubs/forum/view/guide-applying-for-oauth-access)). Chess.com staff then create a client for your exact redirect URI.
  - No SLA; some applicants report long waits.
  - Endpoints:
    - authorize: `https://oauth.chess.com/authorize`
    - token: `POST https://oauth.chess.com/token`
    - JWKS: `oauth.chess.com/certs`
  - Auth Code + PKCE (S256), scopes `openid profile email`.
  - The identity arrives in the `id_token`. The exact claim names are **not documented**, so confirm them once you have a client.
  - Docs: [Getting started with Chess.com OAuth 2.0](https://chesscom.notion.site/Getting-started-with-Chess-com-OAuth-2-0-Server-5958e57c8c934a3aa7abda2d670969e8).
- **The access token gives no private data.** Its only use against `api.chess.com` is lifting the rate limit. **Game data is public anyway**, so OAuth is purely about *proving identity*.
- **Lichess OAuth is open to anyone.** PKCE with no registration (pick any `client_id`). Endpoints: `https://lichess.org/oauth` and `POST /api/token`; identity from `GET /api/account` ([Flask example](https://github.com/lakinwecker/lichess-oauth-flask)).

### Recommended approach
1. **Apply for Chess.com OAuth now.** It's free, and the wait is the long pole.
2. **Ship meanwhile with "Connect Chess.com username + verify ownership":**
   1. The user enters a username.
   2. We generate a code such as `CM-7F3K9Q` (valid for 15 minutes).
   3. The user pastes it into the **Location** field of their Chess.com profile. The PubAPI profile has `location` and `name` but **no `bio` field**.
   4. We poll `GET https://api.chess.com/pub/player/{username}` for up to about 2 minutes, checking that `location` contains the code.
   5. The user can then remove it.
   6. Unverified mode ("just let me look at a username") can exist, but practice decks and plans should be tied to a verified owner.
3. **When the OAuth client arrives,** add the button "Sign in with Chess.com". Do PKCE in the backend (confidential client), validate the `id_token` against JWKS, and map the username.
   - Optionally keep the refresh token, encrypted, to sync faster.
   - Otherwise discard tokens; community advice is not to store them.
4. **Add Lichess as a second provider** via PKCE. It's cheap and gives a second game source.
5. **Our own session:** after any of the above, issue an httpOnly, Secure, SameSite=Lax session cookie (Flask-Login or signed JWT). Keep a CSRF token for POSTs.
   - `users` doc: `{_id, providers: [{type: "chesscom", username, verified_at, method: "location_code"|"oauth"}], created_at, settings}`.

**Wording:** until OAuth is approved, say "Connect your Chess.com account", not "Sign in with Chess.com". Don't use Chess.com logos or move-classification glyphs ([PubAPI terms](https://www.chess.com/news/view/published-data-api), [User Agreement](https://www.chess.com/legal/user-agreement)). Design your own label icons.

---

## 4. Game import and incremental sync

PubAPI (no auth): base `https://api.chess.com/pub`.

| Purpose | Endpoint |
|---|---|
| Profile | `/player/{u}` (lowercase username) |
| Ratings | `/player/{u}/stats` (`chess_rapid`, `chess_blitz`, `chess_bullet`, `chess_daily`…) |
| Months list | `/player/{u}/games/archives` (oldest first) |
| Games of a month | `/player/{u}/games/{YYYY}/{MM}` |

**Game fields we use:**
- Present on every game: `uuid`, `url`, `pgn` (with `[%clk]` for live games, plus `ECO`/`ECOUrl` headers), `time_control`, `time_class`, `rules`, `rated`, `end_time`, `initial_setup`, `eco`.
- Each side: `white`/`black` `{username, rating, result, uuid}`.
- Optional: `accuracies` (only on games the player reviewed).

**Rules of the road** ([PubAPI](https://www.chess.com/news/view/published-data-api)):
- **Serial requests are unlimited; parallel requests get 429.** Use one in-flight request per sync worker, with exponential backoff on 429 and a 15 s timeout.
- Send a real User-Agent with contact info: `ChessMetrics/2.0 (contact: you@example.com)`.
- Use **ETag / `If-None-Match`**, which returns 304. `If-Modified-Since` was unreliable in testing. Send `Accept-Encoding: gzip`.

**Sync algorithm:**
```
sync(user):
  archives = GET /games/archives
  for month in archives:
      state = sync_state[user][month]           # {etag, fetched_at, complete}
      if state.complete and month < previous_month: continue
      resp = GET month with If-None-Match: state.etag
      if 304: continue
      for g in resp.games:
          if g.rules != "chess": skip (store but don't analyze 960/variants)
          games.update_one({uuid: g.uuid}, {$setOnInsert: normalize(g)}, upsert=True)
      state = {etag, fetched_at, complete: month < current_month}
  enqueue analysis for games where analysis_version < CURRENT
```
- Re-validate the current and previous month on every sync. Daily games finish late, and past months change when accuracies are added.
- Store the raw game, plus a normalized `result_code` and `termination`:
  - From the loser's `result`: `checkmated`, `resigned`, `timeout`, `abandoned`, `lose`.
  - Draws: `agreed`, `repetition`, `stalemate`, `insufficient`, `50move`, `timevsinsufficient`.
- Trigger sync on login, plus a nightly job for active users.

---

## 5. Analysis engine v2

### 5.1 Engine settings (how Lichess does it)
- Lichess fishnet analyses with a **node budget and MultiPV 1**: 1,000,000 nodes for a user-requested analysis, 100k–300k for automated jobs ([Work.scala](https://github.com/lichess-org/lila/blob/master/modules/fishnet/src/main/Work.scala)).
- **MultiPV > 1 weakens the main line** ([Stockfish FAQ](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html)).
- Use **nodes rather than depth or movetime**. Nodes are reproducible and machine-independent.

**Recommended two-pass design:**

| Pass | What | Limit | MultiPV |
|---|---|---|---|
| 1 | Every position of every game | `nodes=250_000` | 1 |
| 2 | Only positions around the **user's** inaccuracies/mistakes/blunders, plus candidate "only move" spots | `nodes=1_500_000`, re-evaluated | 2 (3+ for puzzles) |

- Workers: **one Stockfish process per core, `Threads=1`, `Hash=64`**, using `python -m backend.workers --procs N`. Leave 1–2 cores free.
- Analyse each of the N+1 positions **once**: eval(after move k) = eval(before move k+1). Pass `game=<id>` to `analyse()` so `ucinewgame` is sent once per game.
- **Eval cache keyed by `(epd, engine_id, nodes, multipv)`.** Opening positions repeat across games, so the first 8–15 plies are almost free after the first few hundred games.
  - **Only cache positions up to about ply 24**, plus the positions used for puzzles.
  - Later positions almost never repeat. Caching everything would mean about 70 rows per game, which reaches terabytes at 100M+ games for almost no hits.
- Terminal positions: checkmate gives ±mate, stalemate and insufficient material give 0, with no engine call.
- Rough budget: 800 games × 80 plies ≈ 64k positions × about 0.15 s ≈ 2.7 CPU-hours. That's **about 25–30 min on 6 cores**, less with the cache. Show progress per game.
- Stockfish path comes from the env var `STOCKFISH_PATH`, falling back to `shutil.which("stockfish")`.

### 5.2 Eval → Win% → per-move accuracy and judgement

This is the formula Lichess publishes ([accuracy page](https://lichess.org/page/accuracy); constants from lila `AccuracyPercent.scala`, reimplemented here since lila is AGPL):

```python
import math

def win_pct(cp_white: int) -> float:
    """White-POV centipawns (mate → ±100000) → White Win% in [0,100]. cp clamped to ±1000."""
    cp = max(-1000, min(1000, cp_white))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)

def move_accuracy(win_before: float, win_after: float) -> float:
    """Both from the MOVER's point of view."""
    if win_after >= win_before:
        return 100.0
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * (win_before - win_after)) - 3.166924740191411
    return max(0.0, min(100.0, raw + 1))
```

- `win_before` = mover-POV Win% of the position before the move, i.e. the eval of the **best** move.
- `win_after` = mover-POV Win% of the position after the **played** move.
- `loss = max(0, win_before - win_after)`. **No `abs()`.**

**Labels.** Use one scheme everywhere and store the raw `loss` so it can be re-thresholded later.

| Label | Rule (loss in Win% points, mover POV) |
|---|---|
| Book | Move is in the opening book prefix (§5.5) |
| Forced | Only one legal move |
| Best | Played move == engine best move |
| Excellent | loss < 2 |
| Good | loss < 5 |
| Inaccuracy | loss ≥ 5 |
| Mistake | loss ≥ 10 |
| Blunder | loss ≥ 20 |
| Miss | Opponent's previous move lost ≥ 10, the best reply would leave you ≥ 80, and your move leaves you between 40 and 65 (below 40 it stays a Blunder). Our heuristic; Chess.com doesn't publish one |
| Great (only move) | Pass 2: move is PV1 and Win%(PV1) − Win%(PV2) ≥ 10; second-best below 93 (~+7, not already winning); ≥ 50 after; not a check evasion or promotion (WintrChess) |
| Brilliant | Pass 2: loss < 2 **and** leaves a non-pawn piece en prise (sacrifice test, see `doc.md` §4.4), with the same gates as Great |

Why these numbers:
- All bands are Chess.com Classification V2 cutoffs on expected points lost (0.02 / 0.05 / 0.10 / 0.20 = 2 / 5 / 10 / 20 Win% points). Analysis v2 used Lichess's 15 for Blunder; v3 switched to Chess.com's 20, which players compare against more often
- Moves flagged ≥ 5 by pass 1 get both positions re-searched at `RECHECK_NODES` (500k) before grading. On 6 benchmark games this cut label disagreement with a 3M-node reference from 11.2% to 6.3% for 2.4× the blitz time (a full 1M-node pass: 6.5% at 11×)
- Bands source ([Chess.com help](https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc)).
- Chess.com's curve is also rating-aware. Ours isn't, unless we later add a Maia-based model (§7.4).

Mate rules (Lichess): see `doc.md` §3.3, which covers MateCreated, MateLost and MateDelayed.

### 5.3 Game accuracy
Use Lichess aggregation: a volatility-weighted mean plus a harmonic mean, averaged. Window size is `clamp(plies/10, 2, 8)`, and the weight is the window's Win% std-dev clamped to [0.5, 12]. Validate with unit tests against known Lichess games.

```python
def _std(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))

def game_accuracy(cps, white_first=True, initial_cp=15):
    """cps[i] = White-POV cp after ply i of the slice. Returns (white_acc, black_acc)."""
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
        acc[white].append((move_accuracy(p, q), weights[i]))
    def agg(l):
        if not l:
            return None
        weighted = sum(a * w for a, w in l) / sum(w for _, w in l)
        harmonic = len(l) / sum(1 / max(1, a) for a, _ in l)
        return (weighted + harmonic) / 2
    return agg(acc[True]), agg(acc[False])
```

- **Include book moves** in accuracy, as Lichess does. Engine evals already rate them about 100.
- **Also store `post_book_accuracy`,** so the opening tab can show "accuracy once you're on your own".

### 5.4 Game phases: port Lichess's Divider (scalachess, MIT)
Source: [Divider.scala](https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Divider.scala). The port was checked against scalachess's own tests.

- **Middlegame starts** at the first position where any of these holds:
  - majors+minors (both sides, non-pawn non-king) ≤ 10, or
  - either back rank has fewer than 4 own pieces, or
  - "mixedness" > 150 (a score over 49 2×2 regions that measures how interlocked the armies are).
- **Endgame starts** at the first position with majors+minors ≤ 6.
- If the endgame index isn't after the middlegame index, there is no middlegame.

```python
import chess
from chess import popcount

def majors_and_minors(b): return popcount(b.occupied & ~(b.kings | b.pawns))
def backrank_sparse(b):
    return (popcount(chess.BB_RANK_1 & b.occupied_co[chess.WHITE]) < 4 or
            popcount(chess.BB_RANK_8 & b.occupied_co[chess.BLACK]) < 4)

def _score(y, w, bl):
    if w == 0:
        if bl == 1: return 1 + y
        if bl == 2: return 2 + (6 - y) if y < 6 else 0
        if bl in (3, 4): return 3 + (7 - y) if y < 7 else 0
        return 0
    if w == 1:
        return {0: 1 + (8 - y), 1: 5 + abs(4 - y), 2: 4 + (7 - y), 3: 5 + (7 - y)}.get(bl, 0)
    if w == 2:
        if bl == 0: return 2 + (y - 2) if y > 2 else 0
        return {1: 4 + (y - 1), 2: 7}.get(bl, 0)
    if w == 3:
        if bl == 0: return 3 + (y - 1) if y > 1 else 0
        return 5 + (y - 1) if bl == 1 else 0
    if w == 4:
        return 3 + (y - 1) if (bl == 0 and y > 1) else 0
    return 0

_REGIONS = [(0x0303 << (x + 8 * y), y + 1) for y in range(7) for x in range(7)]
def mixedness(b):
    W, B = b.occupied_co[chess.WHITE], b.occupied_co[chess.BLACK]
    return sum(_score(yy, popcount(W & r), popcount(B & r)) for r, yy in _REGIONS)

def divide(boards):
    """boards[0]=start, boards[i]=after ply i → (middle_ply|None, end_ply|None)."""
    mid = next((i for i, b in enumerate(boards)
                if majors_and_minors(b) <= 10 or backrank_sparse(b) or mixedness(b) > 150), None)
    end = next((i for i, b in enumerate(boards) if majors_and_minors(b) <= 6), None) if mid is not None else None
    return (mid if mid is not None and (end is None or mid < end) else None), end
```

Rules:
- Ply p is Opening if `p < middle`, Endgame if `p >= end`, and Middlegame otherwise.
- Per-phase accuracy runs the full game-accuracy algorithm on each slice. The starting eval is the ply before the slice (Lichess `phaseAccuracies`).
- A phase the game never reached is **absent, not 0**. Show "reached the endgame in N of M games".
- Skip phase slices with fewer than 3 of the user's moves.

### 5.5 Openings and book moves
- **Opening name:** use [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (CC0, about 3.8k named positions).
  - Build an `epd → {eco, name}` map at startup.
  - Walk the game up to 40 plies, stopping when fewer than 20 pieces remain, and keep the **deepest** match.
  - Matching by position means **transpositions work**.
- **Hierarchy:**
  - `family` = the text before ":".
  - `variation` = the text after ":" up to the first ",".
  - `subvariation` = the rest.
  - Aggregate at all three levels and let the UI drill down.
- **Fallback:** the Chess.com `ECO` header or the `eco` URL slug (`re.split(r"-\d+\.", slug)[0]`), only when no match is found.
- **Book moves:** a move is book if the position after it is in the openings EPD set **or** in `Book.bin` (polyglot) with weight ≥ threshold.
  - Book is a **contiguous prefix** per game. Once *either* player leaves book, the rest is non-book.
  - Store `book_exit_ply` and `left_book_by`.
- **Opening outcome metrics per line:**
  - games, score %, accuracy (opening phase and post-book)
  - **eval at middlegame start** (mover POV): did you come out of the opening OK?
  - mistakes in the opening
  - most common deviation move

### 5.6 Clocks and time
- Parse `[%clk h:mm:ss(.t)]` with `node.clock()` in python-chess.
- Compute:
  - `clock_left` (seconds)
  - `move_time = prev_clock_same_side - clock_left + increment`
  - `clock_pct = clock_left / (base + 40*inc)`, as in Lichess `estimateTotalTime`
- Time-pressure bands (Lichess): ≤3%, 3–10%, 10–25%, 25–50%, ≥50%.

### 5.7 Endgame type and conversion
- At the first quiet ply (no capture in the previous 2 plies) of the endgame segment, classify by material:
  - pawn, rook, queen, bishop (same or opposite colour), knight, bishop vs knight, rook vs minor, rook+minor, queen+rook, and so on.
  - Also store the signature string `KRPPvKRP` for drill-down.
  - Classify by counting Q/R/B/N per side, using bishop square colours for same vs opposite bishops. Stockfish's endgame codes (KRPKR, KBNK…) are a good naming reference.
- **Conversion / resourcefulness** (Aimchess-style definitions; thresholds are ours):
  - *Reached winning:* mover-POV Win% ≥ 75 after 2 consecutive own moves.
  - *Conversion rate:* wins ÷ games that reached winning. "Blown" games (drawn or lost from winning) are listed separately as review material.
  - *Save rate:* (draws + wins) ÷ games where Win% ≤ 25.
  - *Endgame-specific versions:* the same, but only counting from the Divider `end` ply onward.
  - Optional exact labels with Syzygy tablebases (≤ 7 pieces) via `chess.syzygy`.
  - Exclude or separate time and abandon terminations.

### 5.8 Per-move record (in `game_moves`, one doc per game holding both colours' moves)
A game is analysed **once, for both colours**. A move belongs to whoever played it (`color` + `games.white/black.player_id`), never to an app user. See §9.
```js
// game_moves: { _id: game_id, version, moves: [ ...one entry per ply... ] }
{
  ply, color,
  san, uci, piece, is_capture, is_check, is_castle,
  fen_before, best_uci,
  cp_before, mate_before, cp_after, mate_after,         // White POV raw
  win_before, win_after, loss,                          // mover POV
  accuracy, label,                                      // §5.2
  phase, is_book,
  clock_left, move_time, clock_pct,
  material_diff,                                        // mover POV, P1 N3 B3 R5 Q9
  difficulty,                                           // optional: share of legal moves within 5 Win% of best (pass 2)
  motifs: []                                            // filled by mining for mistakes (§6.2)
}
```

### 5.9 Per-game record (`games.analysis`)
All fields are stored for **both colours**, so the same doc serves both players.
```js
{
  version, engine_id, nodes, analysed_at,
  accuracy: {white, black}, post_book_accuracy: {white, black},
  phases: {middle_ply, end_ply,
           accuracy: {opening: {w, b}, middlegame: {...}, endgame: {...}}},
  opening: {eco, name, family, variation, ply, source: "lichess-db"|"chesscom-header"},
  book_exit_ply, left_book_by,
  eval_at_middlegame,                                   // White POV; flip for Black
  endgame: {type, signature, start_ply} | null,
  peaks: {white: {max_win, min_win, reached_winning, reached_losing}, black: {...}},
  counts: {white: {best, excellent, ..., blunder, miss}, black: {...}},
  key_moments: [ply...]                                 // largest |Δwin|
}
```

---

## 6. Practice: puzzles from the user's own games

### 6.1 Which positions become exercises
For every **user** move labelled Inaccuracy or worse (loss ≥ 5), store a `mistake` with:
- the position before the move, the move played, and `loss`
- phase, clock, opening and endgame type

Then classify it:

| Kind | Meaning | Exercise mode |
|---|---|---|
| `missed_tactic` | Before the move a forcing win existed (the puzzle test below passes) and the user didn't play it | **Unique-solution puzzle**: the full line is the solution |
| `allowed_tactic` | The user's move let the opponent have a forcing tactic | "Spot the danger": the user replays the position and must avoid the blunder |
| `positional` | Neither of the above | **Retry with an accept set**: any move within tolerance passes |

**Unique-puzzle test.** These are the ideas from the Lichess puzzle generator ([ornicar/lichess-puzzler](https://github.com/ornicar/lichess-puzzler), **AGPL**, so reimplement rather than copy):
- Run MultiPV 2 at pass-2 depth.
- An attacker move is "only" if one of these holds:
  - it is the single legal move, or
  - it is mate in 1 and the second move isn't also winning (`win_chances(second) ≤ 0.6`), or
  - `win_chances(best) > win_chances(second) + 0.7` on the −1..1 scale (about 35 Win% points).
- Extend the line: the attacker plays the only move, the defender plays the engine's best reply. Repeat while the attack stays unique and the eval stays ≥ +2.00, or until mate (mate puzzles: mate within 15).
- Trim the line so it ends on an attacker move that had real alternatives.
- Drop 1-move lines, except mates.
- For your own games, relax the trigger. Lichess requires a +0.6 swing caused by the opponent's last move; for "missed win" puzzles it's enough that the win existed.

**Retry accept set** (Lichess "Learn from your mistakes", [retroCtrl.ts](https://github.com/lichess-org/lila/blob/master/ui/analyse/src/retrospect/retroCtrl.ts)):
- Accept any move whose Win% is within **4 points** of the best move (`povDiff > -0.04` on Lichess's halved scale), plus the engine move and any mate.
- Precompute the accept set with MultiPV, about 5 lines, and store it.

### 6.2 Motif tagging (what *kind* of mistake)
Run a tagger over the solution line. Use the line the user missed for missed tactics, and the opponent's refutation for allowed tactics. Motif names follow Lichess's puzzle themes so they line up with the Lichess puzzle DB:
- `fork`, `pin`, `skewer`, `discoveredAttack`, `hangingPiece`, `trappedPiece`
- `backRankMate`, `smotheredMate`, `mateIn1..5`
- `sacrifice`, `deflection`, `attraction`, `capturingDefender`, `xRayAttack`, `intermezzo`, `quietMove`
- `exposedKing`, `kingsideAttack`/`queensideAttack`
- `promotion`, `advancedPawn`
- `pawnEndgame`, `rookEndgame`, …

The heuristics are described in [cook.py](https://github.com/ornicar/lichess-puzzler/blob/master/tagger/cook.py) (AGPL). **Write our own implementation** from those definitions. Start with the high-value five, then add more:
- **hangingPiece:** the first solution move captures an undefended non-pawn piece, and it isn't a recapture.
- **fork:** a non-king solution move lands safely and attacks ≥ 2 enemy pieces that are each worth more than the mover or undefended.
- **pin:** an enemy piece is pinned (`board.is_pinned`) and the pin wins material or stops a defence.
- **backRankMate:** mate with the king on its back rank, escape squares blocked by its own pieces, and the checker on the back rank.
- **mateInN:** from the length of the mate line.

Result: "You **missed** 23 forks and **allowed** 31 (vs about 12 / 18 for peers)." This is the Chess.com Insights "Tactics" split plus the Lichess Insights **Awareness** and **Luck** metrics:
- *Awareness:* % of opponent mistakes you punished.
- *Luck:* % of your mistakes the opponent didn't punish.

### 6.3 Spaced repetition
Use **FSRS** via [`py-fsrs`](https://github.com/open-spaced-repetition/py-fsrs) (MIT). It is a modern, open alternative to SM-2.

```python
from fsrs import Scheduler, Card, Rating
scheduler = Scheduler(desired_retention=0.9)
card, log = scheduler.review_card(card, rating)   # card.due → next review
```

Rating mapping:

| Outcome | Rating |
|---|---|
| Failed or revealed the solution | `Again` |
| Solved after a wrong first try or a hint | `Hard` |
| Solved | `Good` |
| Solved in < 30% of the user's median time | `Easy` |

Deck rules:
- New cards per day are capped (for example 15), prioritized by `loss × motif weakness weight` (§7.3).
- Due cards come first.
- Never show a puzzle from a game in the user's last 24 h before they've seen its review.

---

## 7. Career insights and weakness detection

### 7.1 Insight engine (Lichess Insights model)
Lichess Insights = **dimension × metric** over per-move entries ([InsightDimension.scala](https://github.com/lichess-org/lila/blob/master/modules/insight/src/main/InsightDimension.scala)). Do the same with Mongo aggregation over `game_moves` joined with `games`, filtered to the moves the player made (§9.5).

**Dimensions:**

| Dimension | Values |
|---|---|
| period (month) | |
| time_class | bullet, blitz, rapid, daily |
| colour | white, black |
| phase | opening, middlegame, endgame |
| opening | family, variation |
| opponent strength | rating diff: ≤ −200, −100, ±100, +100, ≥ +200 |
| piece moved | |
| clock_pct band | |
| eval-before band | −600 … +600 |
| material imbalance band | |
| endgame type | |
| castling | own and opponent: kingside, queenside, none |
| queens traded | yes / no |
| result, termination | |

**Metrics:**

| Metric | Meaning |
|---|---|
| accuracy | |
| ACPL | for familiarity |
| blunder/mistake rate per 100 moves | |
| score % | |
| awareness | % of opponent mistakes punished |
| luck | % of own mistakes not punished |
| conversion rate | |
| save rate | |
| avg move time | |
| performance rating | |

Precompute the common cells into `user_stats` after each sync; run ad-hoc queries live.

### 7.2 Skill areas (Aimchess-style; formulas are ours since Aimchess doesn't publish theirs)

| Area | Score from |
|---|---|
| Opening | % of games with no Mistake/Blunder before `middle_ply` + avg eval at middlegame start + post-book accuracy |
| Tactics | Awareness (punish rate) + allowed-tactic rate per 100 moves + missed-tactic rate |
| Middlegame | Middlegame accuracy + blunder rate in middlegame |
| Endgame | Endgame accuracy + endgame conversion and save rates (by type) |
| Advantage capitalization | Conversion rate from Win% ≥ 75 |
| Resourcefulness | Save rate from Win% ≤ 25 |
| Time management | Blunder rate at clock_pct < 10% vs ≥ 25%, flag-loss %, share of time used in the first 15 moves |

Show each as a **percentile against a peer band**: the user's rating ±100, same time class (§7.4).

### 7.3 Ranking weaknesses
For each candidate cell (motif, phase, opening line, endgame type, time band):
```
priority = frequency × avg_win_lost × (user_rate / peer_rate)
```
- `frequency`: how often the situation occurs per 100 games.
- Require a minimum sample (for example ≥ 15 occurrences) and show confidence. Use a Wilson interval for rates.

Show the top 3–5 as "Your biggest leaks", each with evidence (example positions from their own games) and a linked drill.

### 7.4 Peer baseline (what "weak" means relative to their rating)
Raw numbers mislead: a 1200 blundering 3× per game isn't "weak" for 1200. Options, in increasing effort:
1. **Start:** compare against the user's own history (trend) and against all ChessMetrics users in the same rating band once you have enough users.
2. **Lichess open DB baseline:** monthly dumps at [database.lichess.org](https://database.lichess.org/) (CC0). Some games already include `%eval` and `%clk`. Compute blunder rate by rating band × phase × clock band × motif **once, offline**, and ship it as a table.
3. **Maia-2** ([paper](https://arxiv.org/abs/2409.20553), [code](https://github.com/CSSLab/maia2), MIT). It gives P(move | position, self Elo, opponent Elo). Use it for:
   - a per-position "difficulty for your rating", e.g. "only 18% of 1400s find this"
   - rating-aware expected points, similar to Chess.com's rating-aware model

   This is what lets a missed move in a hard position count less than a missed move in an easy one ([Anderson et al. 2016](https://arxiv.org/abs/1606.04956), [Guid & Bratko 2006](https://en.chessbase.com/news/2006/world_champions2006.pdf)).

---

## 8. Turning weaknesses into a study plan

| Weakness type | Recommendation |
|---|---|
| Missed or allowed motif X | (1) Own-game SRS cards tagged X. (2) Themed puzzles: filter the Lichess puzzle DB CSV (`lichess_db_puzzle.csv.zst`, CC0, about 6M puzzles; columns `PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags`) by theme X, rating about the user's level ±150, popularity > 80. Serve them in-app. Note: FEN is the position *before* the opponent's move; apply `Moves[0]` first. |
| Opening line with a bad score or bad eval out of book | Show the line, the user's most common deviation, and the move stronger players choose. Query the Lichess explorer (now needs an OAuth token; cache aggressively) or a local polyglot book. Add the correct continuation as an "opening card" in the SRS deck (Chessable-style). If it's consistently below peers, suggest an alternative line. |
| Endgame type X: low accuracy or conversion | Drills: Lichess Practice studies (key squares, opposition, Lucena/Philidor, basic and practical rook endgames, checkmate patterns), puzzle themes `rookEndgame`/`pawnEndgame`/…, and "play out your winning position vs Stockfish" from their own blown endgames. |
| Conversion (blown wins) | List of blown games with the moment of the blunder. "Win this position against the engine" trainer. |
| Time pressure | Show the blunder-rate vs clock chart. Recommend a time budget (for example ≤ 25% of the clock by move 15), faster tactics (timed puzzle sets), and longer time controls for practice. |
| Low middlegame accuracy with no single motif | Retry deck of `positional` mistakes, plus their key moments from recent games. |

Weekly plan generator: take the top 3 weaknesses and give each a daily quota, for example 10 SRS cards, 10 themed puzzles, and 1 endgame drill. Re-score weekly and show the trend for each weakness.

---

## 9. Data model (MongoDB)

### 9.1 Core rule: separate *game facts* from *user state*

A game is an objective event between two **chess accounts** (players). Its import, engine analysis and mistakes are the same no matter which app user is looking. So:

- **Shared layer, keyed by game or player, never by app user:** `players`, `games`, `game_moves`, `evals`, `mistakes`. Each game is stored once and analysed once, for both colours.
- **Personal layer, keyed by app user:** `users`, `srs_cards`, `review_log`, settings and plans.
- **Derived layer, keyed by player:** `player_stats`. It can always be rebuilt from the shared layer.

"My games" is not a list stored on the user. It is the query `games where white.player_id = P or black.player_id = P`.

### 9.2 Collections

| Collection | `_id` (natural key) / indexes | Layer | Contents |
|---|---|---|---|
| `players` | `_id = "chesscom:<player uuid>"` (or `"lichess:<id>"`); index `(platform, username_lower)` | shared | Username, avatar, current ratings, `last_synced_at` |
| `users` | ObjectId; unique `linked_players` | personal | Login identity, `linked_players: ["chesscom:…", "lichess:…"]`, verification method, settings |
| `sync_state` | `_id = "<player_id>:<YYYY-MM>"` | shared | ETag, fetched_at, complete flag. Keyed by **player**, so a month is fetched once per account. |
| `games` | `_id = "chesscom:<game uuid>"`; indexes `(white.player_id, end_time)`, `(black.player_id, end_time)`, `(analysis_state.status)` | shared | Raw PubAPI game, normalized fields, `white`/`black: {player_id, username, rating, result}`, `analysis_state` (§9.4), `analysis` summary (§5.9) |
| `game_moves` | `_id = game_id` | shared | Per-ply records for both colours (§5.8) |
| `evals` | unique `(epd, engine_id, nodes, multipv)` | shared | Position cache across *all* games. It dedupes common opening positions and repeated positions in different games. |
| `mistakes` | `_id = "<game_id>:<ply>"`; index `(player_id, kind)`, `(player_id, motifs)` | shared | One per bad move, owned by the **player who made it**. Includes the exercise (start_fen, solution or accept_set, tags, mode). |
| `srs_cards` | unique `(user_id, mistake_id)`; index `(user_id, due)` | personal | FSRS state |
| `review_log` | index `(user_id, reviewed_at)` | personal | Rating, time, first try, hint used |
| `player_stats` | `_id = player_id` | derived | Precomputed insight cells, skill areas, weaknesses. The plan is generated from it. |

Replace `games_by_month` (arrays of ObjectIds) with queries on `games`.

### 9.3 Why a game is never imported or analysed twice

1. **The natural `_id` makes duplicates impossible.** Using the Chess.com game `uuid` as `_id` (prefixed with the platform) means the database itself rejects a second copy. Every import is an upsert:
   ```python
   games.update_one({"_id": f"chesscom:{g['uuid']}"},
                    {"$setOnInsert": normalize(g)}, upsert=True)
   ```
   If A and B played each other and A syncs first, B's later sync hits the existing doc and changes nothing.
2. **Players are identified by Chess.com's player `uuid`,** not the username. Game JSON includes `white.uuid`/`black.uuid`, and it survives username changes.
3. **Analysis is claimed atomically.** A worker may only analyse a game it wins in this claim:
   ```python
   claimed = games.find_one_and_update(
       {"_id": gid,
        "$or": [
            {"analysis_state": {"$exists": False}},                       # never analysed
            {"analysis_state.status": {"$in": ["done", "failed"]},        # outdated (or retryable)
             "analysis_state.version": {"$lt": ANALYSIS_VERSION}},
            {"analysis_state.status": "running",                          # crashed worker
             "analysis_state.lease_until": {"$lt": now}},
        ]},
       {"$set": {"analysis_state": {"status": "running", "version": ANALYSIS_VERSION,
                                   "worker": WORKER_ID, "lease_until": now + 10*MIN}}})
   if claimed is None: return            # already done, or someone else is on it
   ```
   On success, set `status: "done"` together with `analysis` and `game_moves`. If both users' syncs enqueue the same game at the same moment, only one worker gets it; the other job exits immediately.
4. **Pass 1 analyses both colours anyway.** Every position is evaluated once, and the eval of a position serves the move before it and the move after it. Labelling White's and Black's moves costs nothing extra. Both colours' data is needed regardless, for example for Awareness ("did you punish your opponent's mistake?").
5. **Pass 2 (deep search for puzzles) is the only colour-specific cost, and it is done lazily.** `games.analysis.mined = {white: bool, black: bool}`. We mine only the colours whose player is a registered app user. When B signs up later, a job mines B's side of games that already exist. A's side is never redone.
6. **The eval cache is a second layer of dedup** at position level. Common opening positions, and identical positions reached in different games, are never searched twice at the same settings.
7. **Re-analysis happens only on purpose.** Bumping `ANALYSIS_VERSION` makes each game eligible once; the claim in step 3 still guarantees one worker per game.

### 9.4 `analysis_state` lifecycle
```
(missing) ──claim──► running ──success──► done(version=V)
                        │                    │
                        ├─fail──► failed(version reset to the old value so it stays claimable,
                        │                attempts++, retry with backoff, give up after 3)
                        └─lease expired ──► claimable again
done(version < CURRENT) ──claim──► running …
```

### 9.5 Reading per-player data
Insights for player P join their games with the moves P made:
```python
pipeline = [
  {"$match": {"$or": [{"white.player_id": P}, {"black.player_id": P}],
              "analysis_state.status": "done"}},
  {"$addFields": {"my_color": {"$cond": [{"$eq": ["$white.player_id", P]}, "white", "black"]}}},
  {"$lookup": {"from": "game_moves", "localField": "_id", "foreignField": "_id", "as": "gm"}},
  {"$unwind": "$gm"}, {"$unwind": "$gm.moves"},
  {"$match": {"$expr": {"$eq": ["$gm.moves.color", "$my_color"]}}},
  # … group by dimension (phase, opening.family, clock band …) → metric
]
```
- This is fine at about 2,000 games × 40 moves per player.
- After each sync, the stats worker writes the common results into `player_stats`, so dashboards read a single document.
- A new game invalidates `player_stats` for **both** of its players. If both are app users, both dashboards update from the one analysis.

### 9.6 Storage estimate
- About 3 KB raw game + 8–10 KB `game_moves` + 1 KB summary ≈ **13 KB per game**. 1M games ≈ 13 GB, plus the eval cache: about 120 bytes per position, and heavily shared.
- **Games between two app users take half the space and half the CPU,** because they are stored and analysed once.
- If `game_moves` grows too large, drop `fen_before` (recomputable from the PGN) and keep it only on `mistakes`.

---

## 10. API (Flask, JSON, session auth)

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/chesscom/start` | Begin verification: returns code (or the OAuth redirect URL once approved) |
| POST | `/auth/chesscom/verify` | Check profile location; create the session |
| GET | `/auth/lichess/login`, `/auth/lichess/callback` | Lichess PKCE |
| POST | `/auth/logout` | |
| GET | `/me` | Profile, linked accounts, sync status |
| POST | `/sync` | Enqueue import plus analysis |
| GET | `/sync/status` | `{games_total, imported, analysed, eta}` |
| GET | `/games?time_class=&opening=&result=&page=` | Paginated list (**scoped to the session user**) |
| GET | `/games/{id}` | Full per-move analysis for the game viewer |
| GET | `/stats/overview` | Headline accuracy, rating trend, skill areas |
| GET | `/stats/openings?color=&level=family\|variation` | Opening table/tree |
| GET | `/stats/phases`, `/stats/endgames`, `/stats/time`, `/stats/tactics` | Tab data |
| GET | `/insights?dimension=&metric=&filters=` | Ad-hoc insight query |
| GET | `/weaknesses` | Ranked list with evidence |
| GET | `/plan` | This week's plan |
| GET | `/practice/next` | Next due card(s) |
| POST | `/practice/{exercise_id}/answer` | `{moves, ms, hint_used}` → result, plus FSRS update |

Run behind gunicorn. Restrict CORS to the frontend origin. Call `load_dotenv()`. Apply rate limits to auth endpoints.

---

## 11. Frontend

Add `react-router`, `@tanstack/react-query`, `react-chessboard` (MIT) and `chess.js` (BSD-2) for the board, move legality and puzzle play.

| Page | Contents |
|---|---|
| Connect | Chess.com username → verification code flow → "importing N games…" progress |
| Overview | Rating and accuracy trend, 7 skill-area radar (percentiles), top 3 weaknesses, today's practice CTA |
| Games | Filterable list → Game viewer: board, eval graph, move list with labels, phase markers, opening name, key moments, "add to practice" |
| Openings | Per colour: family → variation tree, with games, score, accuracy, eval out of book, mistakes, and example games |
| Phases | Accuracy per phase over time, with the reached-phase counts |
| Tactics | Missed vs allowed per motif, awareness and luck, example positions |
| Endgames | By type: accuracy, conversion, saves, blown games |
| Time | Blunder rate by clock band, time-use curve, flag losses |
| Practice | SRS session on the board, with motif chips, hints and streaks |
| Plan | Weekly plan with checkboxes and links to drills |

Remove all hard-coded usernames and openings, and fix `BookMove.jsx`'s NaN sum. Use your own label icons, not Chess.com's glyphs.

---

## 12. Fixing the current code: concrete steps

1. **Repo hygiene**
   - Add `python-chess`, `fsrs`, `gunicorn`, `zstandard`, `mongomock` (tests). No Redis: the queue lives in MongoDB (`backend/jobs.py`), and sessions use Flask signed cookies to `req.txt`.
   - Call `load_dotenv()`.
   - Add a `.env.example` with `MONGO_URL`, `REDIS_URL`, `STOCKFISH_PATH`, `CHESSCOM_UA`, `SECRET_KEY`.
   - Move JSON, txt and pgn artefacts out of git.
2. **Package layout**
   ```
   backend/
     app.py               # Flask app factory, blueprints
     auth/                # chesscom verify, (later) oauth, lichess pkce
     sync/chesscom.py     # PubAPI client: serial, ETag, backoff, normalize()
     analysis/
       engine.py          # pool, eval cache, limits
       winpct.py          # win_pct, move_accuracy, game_accuracy (+tests)
       divider.py         # phases (+tests vs scalachess cases)
       openings.py        # lichess TSV loader, classify, split_name
       book.py            # polyglot + contiguous-prefix logic
       labels.py          # §5.2 thresholds, mate rules, miss/great/brilliant
       endgame.py         # type, signature, conversion
       game.py            # analyse_game(pgn_str) -> (game_doc, move_docs)
     mining/              # mistakes, puzzle extraction, motif tagger
     practice/            # FSRS scheduling, answer checking
     stats/               # insight aggregation, skill areas, weaknesses, plan
     workers.py           # worker loop: queued jobs + claiming games for analysis
   ```
3. **Delete the module side effects** in `analysis.py`: no engine or PGN at import. `analyse_game` takes a PGN **string**, parses it, tolerates a missing Elo, and returns data. The caller owns the engine.
4. **Replace `calc_CPL`, `calc_accuracy`, `calc_mate_accuracy`, `classify_move`** with `winpct.py` + `labels.py` (mover POV, no `abs`, a single threshold table).
5. **Replace `game_phase`** with `divider.py`.
6. **Replace the ECO-slug opening logic** with `openings.py`, and the book logic with `book.py`.
7. **Replace `data.py`** with `stats/` aggregations over `game_moves`/`games` for **all** time classes, filtered by the player's `player_id`. Fix the termination codes. Only the **user's** blunders go into mistakes.
8. **server.py:** drop `POST /user`, scope every query to the session user, and add the endpoints in §10.
9. **Tests:**
   - Golden tests for `win_pct` and accuracy (compare with Lichess's displayed accuracy on 5–10 public Lichess games that have computer analysis).
   - Divider tests (port the scalachess `DividerTest` cases).
   - Opening classification on transposition examples.
   - Label tests on mate-created and mate-lost positions.
10. **Re-analysis:** set `ANALYSIS_VERSION = 2`. The worker re-processes every game with `analysis.version < 2`.

---

## 13. Roadmap

| Milestone | Scope | Outcome |
|---|---|---|
| **M0: Correct core** (≈1 wk) | §12 steps 1–6 and 9: new analysis package with tests, eval cache, engine pool | Trustworthy accuracy, labels, phases and openings on existing data |
| **M1: Multi-user + import** (≈1 wk) | Username + location-code verification, sessions, PubAPI sync with ETag, Mongo-backed workers, sync progress UI; **submit the Chess.com OAuth application** | Any user can connect and get all games analyzed |
| **M2: Career dashboard** (≈1–2 wk) | `game_moves` + `player_stats`, stats aggregations, Overview / Games viewer / Openings / Phases / Endgames / Time pages | The "detailed career analysis" |
| **M3: Practice** (≈1–2 wk) | Mistake mining, pass-2 analysis, unique puzzles + retry accept sets, motif tagger v1 (5 motifs), FSRS deck, Practice page | Users drill their own blunders |
| **M4: Weaknesses + plan** (≈1 wk) | Skill areas, weakness ranking, Lichess puzzle-DB themed sets, endgame drill links, weekly plan | "What to practice / what to learn" |
| **M5: Peer baselines** (ongoing) | Lichess DB baseline tables by rating band, Maia-2 difficulty, Lichess account support, Chess.com OAuth once approved | Weaknesses relative to peers; rating-aware labels |

---

## 14. Licensing and ToS notes

| Item | License / terms | Implication |
|---|---|---|
| python-chess | GPL-3.0 | Fine for a hosted service. If you ever *distribute* the backend, GPL applies. |
| lila, lichess-puzzler | **AGPL-3.0** | Don't copy their code into a hosted app unless you open-source the whole service under AGPL. Reimplement from the published formulas and descriptions. Numeric thresholds and formulas are facts. |
| scalachess (Divider) | MIT | Porting is fine; keep the attribution. |
| chess-openings, Lichess puzzle DB and game DB | CC0 | Free to use. |
| py-fsrs, react-chessboard, Maia-2 | MIT | Free to use. |
| chess.js | BSD-2 | Free to use. |
| Chess.com games | Public | Use them through the PubAPI only; no site scraping. Don't use bulk Chess.com data to train models (User Agreement §4). Don't copy Chess.com glyphs, board styles or trademarks. |

---

## 15. Cost at scale (estimate, October 2026)

### 15.1 Measured engine speed
Stockfish 19, `Threads=1`, `Hash=64`, run on `game.pgn` on the dev laptop:

| Test | Result |
|---|---|
| Pass 1 (250k nodes, MultiPV 1), 1 process | **266 ms/position** (0.94 M nodes/s) |
| Pass 2 (1.5M nodes, MultiPV 2), 1 process | **1.8 s/position** |
| Pass 1, 8 processes in parallel | 79 ms/position effective (0.41 M nodes/s per process) |

Notes:
- With 8 processes, each one runs slower: a laptop shares power and heat across its cores and mixes performance and efficiency cores.
- Server cores typically sustain 1.5–2.5 M nodes/s each. The numbers below assume a conservative **0.2 s per position** for pass 1.
- **Re-benchmark on the target server before committing.**

### 15.2 Workload model
| Item | Assumption | Engine time |
|---|---|---|
| Pass 1 per game | about 70 uncached positions × 0.2 s | 14 s |
| Pass 2 per game | about 1.5 user mistakes/blunders × about 4 s (MultiPV + puzzle line) | 6 s |
| **Per game** | | **≈ 20 s ≈ 0.0056 core-hours** |
| Onboarding a new user | 1,500 games of history (the cap matters, see §15.4) | **≈ 8.3 core-hours** |
| Active user per month | about 3 games/day | **≈ 0.5 core-hours** |

Two things drive cost:
- **New sign-ups**, through history import, dominate.
- **Latency** drives *peak* capacity, not monthly average. Analyse the latest 100 games first (about 0.55 core-hours, so about 2 min on 16 cores), then backfill the rest at low priority.

### 15.3 Monthly cost by scale
Unit prices, all approximate. Check before buying; Hetzner changed its dedicated prices on 15 June 2026.
- **Hetzner dedicated:** about $7–16 per physical core per month (AX42 8-core about €47–97, AX102 16-core about €157–257) ([Hetzner price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)).
- **AWS c7a spot:** about $0.018 per core-hour ($0.074/h for 4 vCPU). On-demand is about $0.051 per core-hour ([c7a.xlarge prices](https://calculator.holori.com/aws/ec2/c7a.xlarge)).
- **MongoDB Atlas:** M30 about $0.54/h, M40 about $1.04/h, M50 about $2.00/h ([MongoDB pricing](https://www.mongodb.com/pricing)).

| | **Small** | **Medium** | **Large** |
|---|---|---|---|
| Monthly active users / new sign-ups per month | 1k / 500 | 10k / 3k | 100k / 20k |
| Engine core-hours per month | ≈ 4,650 | ≈ 29,900 | ≈ 216,000 |
| Worker cores (at 70% utilization) | ≈ 9 | ≈ 60 | ≈ 425 |
| Compute on Hetzner dedicated | ≈ $110 | ≈ $700 | ≈ $5,000 |
| Compute on AWS spot (autoscaled) | ≈ $90 | ≈ $550 | ≈ $4,000 |
| Compute on AWS on-demand | ≈ $240 | ≈ $1,500 | ≈ $11,000 |
| Games stored (1,500 per user, 13 KB each) | 1.5M ≈ 20 GB | 15M ≈ 200 GB | 150M ≈ 2 TB (≈ 0.7 TB compacted and compressed) |
| Database, self-hosted 3-node replica set | on the app box, ≈ $0–50 | ≈ $250 | ≈ $700–1,000 |
| Database, MongoDB Atlas | M10–M30, ≈ $60–400 | M40, ≈ $760 | M60+ sharded, ≈ several $k |
| API + CDN + backups + monitoring | ≈ $30–60 | ≈ $150–300 | ≈ $500–1,000 |
| **Total, self-managed (Hetzner)** | **≈ $150–250** | **≈ $1.1k–1.3k** | **≈ $6k–7k** |
| **Total, AWS + Atlas** | **≈ $250–700** | **≈ $1.5k–2.6k** | **≈ $10k–20k+** |

That works out to roughly **$0.06–0.20 per active user per month**, plus **$0.10–0.40 one-off per new user** for importing their history.

### 15.4 Cost levers, biggest first
1. **Cap the default history.** For example, the last 12 months or 1,000 games, with older games on request or for supporters. A bullet player with 30k games costs 20× the average user.
2. **Analyse in the user's browser.** Stockfish WASM runs pass 1 locally, which is how Lichess runs local analysis. This could cut server CPU by 50–80% during onboarding.
   - Catch: shared games also affect the opponent's stats. Only trust server-side evals for games involving another registered user, or spot-check the client's work.
3. **Use fewer nodes for fast games.** Bullet and blitz at about 100k nodes (Lichess uses 100k–300k for automatic jobs) roughly halves pass-1 cost.
4. **Make pass 2 lazy.** Mine puzzles only when the user opens Practice, and only from recent games.
5. **Spot or preemptible workers.** Jobs are already idempotent with leases (§9.3), so an interrupted worker just loses its claim and another picks it up.
6. **Use Hetzner/OVH dedicated servers over hyperscalers.** They are about 2–3× cheaper for steady CPU load. Keep a small spot pool for spikes.
7. **Use compact storage.** Pack `game_moves` as short-key arrays or binary, drop `fen_before` (recomputable from the PGN), and use zstd compression in MongoDB's storage engine. That makes storage 3–4× smaller.
8. **Dedupe across users** (§9.3). This saves the most in communities where users play each other, such as clubs and coaching groups.

### 15.5 Other scale constraints
- **Chess.com PubAPI:** serial requests are unlimited, but parallel requests from one IP risk 429s.
  - At large scale, spread sync workers over a few egress IPs, or use a queue with one request in flight per IP.
  - An approved OAuth token removes the limit.
  - Always send a contact User-Agent.
- **Peak sign-ups** (for example after a streamer mention) are what break the onboarding SLA. Autoscale spot workers on queue depth, and show "latest 100 games ready, history importing…".

---

## 16. Key sources

**Chess.com:**
- [PubAPI](https://www.chess.com/news/view/published-data-api)
- [OAuth docs](https://chesscom.notion.site/Getting-started-with-Chess-com-OAuth-2-0-Server-5958e57c8c934a3aa7abda2d670969e8) · [OAuth application](https://www.chess.com/blog/CHESScom/chess-com-oauth-login-connected-board-application)
- [Move classification](https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc)
- [Insights](https://support.chess.com/en/articles/8708925-what-is-insights-on-chess-com)
- [User Agreement](https://www.chess.com/legal/user-agreement)

**Lichess:**
- [Accuracy](https://lichess.org/page/accuracy)
- [AccuracyPercent.scala](https://github.com/lichess-org/lila/blob/master/modules/analyse/src/main/AccuracyPercent.scala) · [Advice.scala](https://github.com/lichess-org/lila/blob/master/modules/tree/src/main/Advice.scala)
- [Divider.scala](https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Divider.scala) · [OpeningDb.scala](https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/opening/OpeningDb.scala)
- [Insight dimensions](https://github.com/lichess-org/lila/blob/master/modules/insight/src/main/InsightDimension.scala)
- [fishnet Work.scala](https://github.com/lichess-org/lila/blob/master/modules/fishnet/src/main/Work.scala)
- [retroCtrl.ts](https://github.com/lichess-org/lila/blob/master/ui/analyse/src/retrospect/retroCtrl.ts)
- [chess-openings](https://github.com/lichess-org/chess-openings) · [puzzler](https://github.com/ornicar/lichess-puzzler) · [database](https://database.lichess.org/) · [API](https://lichess.org/api)

**Spaced repetition:**
- [py-fsrs](https://github.com/open-spaced-repetition/py-fsrs) · [SM-2](https://super-memory.com/english/ol/sm2.htm) · [Chessable scheduling](https://support.chessable.com/en/articles/9043598-how-does-the-spaced-repetition-scheduling-work)

**Other tools:**
- [Aimchess](https://aimchess.com/) · [Stockfish FAQ](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html)

**Research:**
- [Maia](https://arxiv.org/abs/2006.01855) · [Maia-2](https://arxiv.org/abs/2409.20553)
- [Anderson et al. 2016](https://arxiv.org/abs/1606.04956) · [Guid & Bratko 2006](https://en.chessbase.com/news/2006/world_champions2006.pdf) · [Regan IPR](https://cse.buffalo.edu/~regan/papers/pdf/ReHa11c.pdf)
