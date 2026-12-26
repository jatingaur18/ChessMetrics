# Backend contracts

This file is the source of truth for document shapes, job handlers and API endpoints. The design rationale is in `PLAN.md` §9.

**Core rule:** game facts are shared and keyed by game or chess account; user state is keyed by app user.
- A game is stored once (`_id = "chesscom:<uuid>"`) and analysed once, for both colours.
- Never put `user_id` on `games`, `game_moves` or `mistakes`.

## Identifiers
- `player_id` = `"chesscom:<player uuid>"`, where the uuid comes from game JSON `white.uuid` / `black.uuid`. Use `"lichess:<id>"` for Lichess.
- `game_id` = `"chesscom:<game uuid>"`.
- `mistake_id` = `"<game_id>:<ply>"`.
- `user_id` = Mongo ObjectId of the `users` doc.

## Collections

### `players` (shared)
```js
{ _id: player_id, platform: "chesscom", username, username_lower, avatar, title, country,
  ratings: { rapid: {last, best}, blitz: {...}, bullet: {...}, daily: {...} },   // from /stats
  sync: { status: "idle"|"queued"|"running"|"error", last_synced_at, games_total, imported, last_error },
  created_at }
```

### `users` (personal)
```js
{ _id: ObjectId, linked_players: [player_id], primary_player: player_id,
  verifications: [{player_id, method: "location_code"|"oauth"|"dev", at}],
  settings: { daily_new_cards: 15 }, created_at }
```

### `verifications` (TTL)
```js
{ _id: code, username_lower, expires_at }
```

### `sync_state` (shared)
```js
{ _id: "<player_id>:<YYYY-MM>", player_id, month: "YYYY/MM", etag, fetched_at, complete }
```

### `games` (shared)
```js
{ _id: game_id, platform: "chesscom", url, pgn, time_control, time_class, rules, rated,
  end_time: Date,                              // UTC
  white: { player_id, username, rating, result },   // result = raw Chess.com code
  black: { ... },
  result: { winner: "white"|"black"|null,
            termination: "checkmate"|"resign"|"timeout"|"abandoned"|"agreed"|"repetition"|
                         "stalemate"|"insufficient"|"50move"|"timevsinsufficient"|"other" },
  chesscom_accuracies: {white, black} | null,
  analysis_priority: int,                      // higher = sooner (recent games of new users)
  analysis_state: { status: "running"|"done"|"skipped"|"failed", version, ... },   // pipeline.py
  analysis: <summary> }                        // shape below
```
- `rules != "chess"` games are stored but never analysed.

### `analysis` summary (written by `backend/analysis/game.py`)
```js
{ version, engine_id, nodes, plies, analysed_at,
  accuracy: {white, black}, post_book_accuracy: {white, black},
  avg_loss: {white, black},   // mean Win% points (expected points x100) lost per move; additive, unlike accuracy (v3+)
  rechecked: int,             // positions re-searched at RECHECK_NODES (v3+)
  phases: { middle_ply, end_ply,
            accuracy: { opening: {white, black}, middlegame: {...}, endgame: {...} } },  // missing key = phase not reached
  opening: { eco, name, family, variation, subvariation, ply, source } | null,
  book_exit_ply, left_book_by: "white"|"black"|null,
  eval_at_middlegame,                          // White-POV cp at middle_ply, or null
  endgame: { type, signature, start_ply } | null,
  peaks: { white: {max_win, min_win, reached_winning, reached_losing}, black: {...} },
  counts: { white: {brilliant, great, best, excellent, good, book, forced, inaccuracy, mistake, miss, blunder}, black: {...} },
  key_moments: [ply],
  mined: { white: bool, black: bool } }
```

### `game_moves` (shared)
```js
{ _id: game_id, version, moves: [row, ...] }
```
Each row:
```js
{ ply, color: "white"|"black", san, uci, piece: "p"|"n"|"b"|"r"|"q"|"k",
  is_capture, is_check, is_castle, fen_before, best_uci,
  cp_before, mate_before, cp_after, mate_after,     // White POV; mates folded into cp as ±(100000-n)
  win_before, win_after, loss,                      // mover POV, Win% 0..100; loss >= 0
  accuracy,                                         // 0..100
  judgement: null|"inaccuracy"|"mistake"|"blunder", // severity, Chess.com V2 cutoffs 5/10/20 Win% (v3+; v2 used 5/10/15). Use for stats
  label,                                            // display: book/forced/best/excellent/good/inaccuracy/mistake/miss/blunder/great/brilliant
  phase: "opening"|"middlegame"|"endgame", is_book,
  clock_left, move_time, clock_pct,                 // seconds / seconds / % of base+40*inc (null if no clocks)
  material_diff,                                    // mover POV before the move (P1 N3 B3 R5 Q9)
  motifs: [],                                       // set by mining for the mover's mistakes
  pv2_gap?, sacrifice_square? }
```

### `mistakes` (shared; owned by the player who made the move)
```js
{ _id: mistake_id, game_id, ply, player_id, color, end_time, time_class,
  fen_before, played_uci, played_san, best_uci, loss, judgement, phase, clock_pct,
  opening_family, endgame_type,
  kind: "missed_tactic"|"allowed_tactic"|"positional",
  motifs: [theme...],                 // Lichess puzzle theme names, e.g. "fork", "hangingPiece"
  exercise: { mode: "unique"|"retry", start_fen,
              solution: [uci],        // unique mode: user move, reply, user move, ... (odd length)
              accept: [uci] },        // retry mode: acceptable first moves
  created_at }
```

### `srs_cards` (personal)
```js
{ _id, user_id, mistake_id, player_id, fsrs: <py-fsrs Card.to_dict()>, due: Date, state,
  reps, lapses, suspended: false, created_at }
```

### `review_log` (personal)
```js
{ user_id, mistake_id, rating: 1..4, correct, hint_used, ms, first_try_uci, reviewed_at }
```

### `player_stats` (derived; rebuildable)
```js
{ _id: player_id, computed_at, games_analysed,
  overview, openings, phases, endgames, time, tactics, skills, weaknesses, plan }
```
The sub-shapes are owned by `backend/stats` and documented in its module docstring.

### `evals` (shared cache)
See `analysis/engine.py`.

### `jobs`
See `jobs.py`.

## Job handlers (`workers.HANDLERS`)

Signature: `handler(db, job, ctx) -> result | None`. `ctx.evaluator` is a lazily started Stockfish `Evaluator`. Raise to fail or retry.

| type | key | payload | module | does |
|---|---|---|---|---|
| `sync_player` | `sync:<player_id>` | `{player_id}` | `backend.sync.chesscom:sync_player_job` | Fetch archives (serial, ETag), upsert games and the player profile, set `analysis_priority` |
| `mine_game` | `mine:<game_id>:<color>` | `{game_id, color}` | `backend.mining.mine:mine_game_job` | Build `mistakes` for that colour, set `analysis.mined.<color>=true`, enqueue `stats:<player_id>` |
| `stats_player` | `stats:<player_id>` | `{player_id}` | `backend.stats.compute:stats_player_job` | Recompute `player_stats` |

## HTTP API

Conventions:
- Prefix `/api`. JSON in and out.
- Errors are `{error}` with a 4xx/5xx status.
- Datetimes are ISO-8601 strings.
- Auth is a session cookie: `api.common.login_required`, `current_user`, `resolve_player`.
- `?player=` defaults to the user's `primary_player`, and must be one of the user's linked players.

**Auth and account** (`backend/api/auth.py`)
- `POST /api/auth/chesscom/start {username}` → `{code, expires_at, instructions}`
- `POST /api/auth/chesscom/verify {username}` → `{user}`. Checks that the profile `location` contains the code, sets the session, links the player, queues a sync.
- `POST /api/auth/dev-login {username}`. Only when `DEV_LOGIN=1`; skips verification.
- `GET /api/auth/lichess/login` and `GET /api/auth/lichess/callback`. Lichess PKCE (optional provider).
- `POST /api/auth/logout`
- `GET /api/me` → `{user_id, primary_player, players: [{player_id, platform, username, avatar, ratings}]}`

**Sync and games** (`backend/api/games.py`)
- `POST /api/sync` → queues `sync_player` for each linked player.
- `GET /api/sync/status` → `{players: [{player_id, status, stage, games_total, imported, analysed, skipped, failed, pending, eta_seconds, rate_per_min, import_progress, current, recent, background, workers_active, worker_missing, last_synced_at, last_error}]}`
  - `stage` is one of `importing`, `analysing`, `finishing`, `error` or `done`.
  - `current` lists the games being analysed now; `recent` lists the last 5 finished. Both use the game list item shape (below), and `recent` also carries `analysed_at`.
  - `import_progress` is `{months_done, months_total, games}` while importing.
  - `background` is `{mining, stats}`: queued puzzle-mining and stats jobs.
  - `rate_per_min` is measured from games finished in the last 15 minutes.
  - `worker_missing` is true when work is waiting but no worker is running.
- `GET /api/games?player=&time_class=&result=win|loss|draw&opening=&color=&page=&page_size=` → `{items, total, page, page_size}`
  - Each item: `{id, url, end_time, time_class, time_control, color, opponent: {username, rating}, rating, result, termination, accuracy, opponent_accuracy, opening: {name, family, eco}, analysed}`
- `GET /api/games/<game_id>` → `{game: {...item fields, white, black, pgn}, analysis: <summary>|null, moves: [row]|null}`

**Stats** (`backend/api/stats.py`; all accept `?player=&time_class=`)
- `GET /api/stats/overview`
- `GET /api/stats/openings?color=white|black&level=family|variation`
- `GET /api/stats/phases`
- `GET /api/stats/endgames`
- `GET /api/stats/time`
- `GET /api/stats/tactics`
- `GET /api/weaknesses`
- `GET /api/plan`

**Practice** (`backend/api/practice.py`)
- `GET /api/practice/next?limit=10` → `{cards: [{mistake_id, start_fen, mode, color, motifs, phase, opening_family, game_id, ply, played_san, due, is_new}]}`. The answer (solution / accept) is NOT included.
- `POST /api/practice/<mistake_id>/answer {moves: [uci], ms, hint_used}` → `{correct, done, expected_reply?, solution?, rating, next_due}`
  - Unique mode is stepwise: the client sends the moves played so far. The server replies with the opponent reply, or `done`.
- `GET /api/practice/hint/<mistake_id>` → `{hint: {from_square, piece}}`
- `POST /api/practice/<mistake_id>/suspend`
- `GET /api/practice/stats` → `{due_now, new_available, reviewed_today, streak_days, retention}`
- `GET /api/mistakes?player=&kind=&motif=&phase=&page=` → `{items, total}`
