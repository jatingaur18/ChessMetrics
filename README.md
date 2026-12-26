# ChessMetrics

The Windows desktop workbench provides an offline PGN database, variation editor,
native Stockfish analysis, opponent scouting and repertoire training.
See the [desktop guide](desktop/README.md) for setup and preparation workflows.

ChessMetrics connects a Chess.com account and analyses the player's **whole career** with Stockfish. It shows:
- accuracy per phase and per opening
- weak areas
- puzzles built from their own mistakes, with spaced repetition
- a weekly study plan

**Further reading:**
- Design and rationale: [`PLAN.md`](PLAN.md)
- Research on how Chess.com and Lichess grade games: [`doc.md`](doc.md)
- Document shapes and API: [`backend/CONTRACTS.md`](backend/CONTRACTS.md)

## How it works
```
Chess.com PubAPI ──sync worker──► games (one doc per game, shared by both players)
                                     │  workers atomically claim un-analysed games
                                     ▼
                        Stockfish pass 1 (every position once, both colours)
                                     ▼
          game_moves + analysis summary ──► mining (deep search on registered players' mistakes)
                                     │                       ▼
                                     │               mistakes → practice deck (FSRS, per user)
                                     ▼
                               player_stats (overview, openings, phases, endgames,
                                             time, tactics, skills, weaknesses, plan)
```
A game between two users is stored and analysed **once** (PLAN.md §9.3).

## Try it without MongoDB
Stockfish is found automatically. The app checks `STOCKFISH_PATH`, then `stockfish` on PATH, then `./engines/`.
```bash
python -m venv venv && venv/Scripts/pip install -r req.txt      # (venv/bin on Linux/macOS)
venv/Scripts/python -m backend.scripts.get_stockfish           # official release into ./engines (once)
venv/Scripts/python -m backend.scripts.demo                    # in-memory DB + API on :5000 + background worker
cd client && npm install && VITE_DEV_LOGIN=1 npm run dev       # http://localhost:5173 → dev login
```
Dev-login with **your Chess.com username** and pick how many of your recent games to analyse (50 – 2,000; you can raise it later from the Games page). The demo caps that choice at 50 games unless you pass `--max-games N`. Every page updates live while games are analysed. Pass PGN files (`demo game.pgn`) to seed extra games.

To compare the colour themes, use the theme button at the bottom of the sidebar, or open `?palette=forest&mode=dark` (palettes: midnight, forest, clay, harbor, moss, charcoal, slate, lagoon).

To see the frontend with no backend at all, run `VITE_MOCK=1 npm run dev`.

## Run for real
**Windows, one command:** `start.cmd` (or `.\start.ps1`) checks setup, starts MongoDB (an existing one on :27017, a local `mongod`, or the Docker `mongo` service), then opens a window each for the API, the sync worker, the analysis workers and the frontend, and opens http://localhost:5173.
```bat
start.cmd              :: 2 analysis workers
start.cmd -Procs 4     :: more Stockfish workers (~150 MB RAM and one core each)
start.cmd -Stop        :: close those windows and stop the mongo container
```

**Game review and analysis board:** click any game to open its review: a board with an evaluation bar, move labels on the board, best-move arrows, accuracy and label counts, key moments and the eval graph. Stockfish 18 (lite, WASM) also runs **in the browser** on whatever position is shown, with up to three engine lines. Drag or click pieces to explore variations, or click a move in an engine line to play it. `/analysis` is a free board where you can load a FEN or PGN. The browser engine is copied from `node_modules/stockfish` into `client/public/engine/` by `npm run dev` / `npm run build`.

Manual start:
```bash
cp .env.example .env            # set SECRET_KEY, CHESSCOM_USER_AGENT (with contact info), …
docker compose up --build       # mongo + api + 4 engine workers + 1 sync worker
cd client && npm run dev        # dev proxy sends /api to :5000
```
Without Docker:
1. Run MongoDB.
2. Start the API with `flask --app backend.app run`.
3. Start engine workers with `python -m backend.workers --procs N`.
4. Start one sync process with `python -m backend.workers --sync-only`.

**Connecting an account:** the user enters their Chess.com username. The app shows a code, the user pastes it into the **Location** field of their Chess.com profile, then presses Verify.

Chess.com's official OAuth exists but needs an approved application (PLAN.md §3).

**Migrating v1 data:** the v1 database stored raw Chess.com games in `chess.games`. Import them with:
```bash
python -m backend.scripts.import_legacy --source-db chess
```

## Tests
```bash
venv/Scripts/python -m pytest backend/tests -q
STOCKFISH_PATH=/path/to/stockfish venv/Scripts/python -m pytest backend/tests -q   # + real-engine smoke test
cd client && npm run lint && npm run build
```

## Layout
| Path | What |
|---|---|
| `backend/analysis/` | Win% and accuracy (Lichess formulas), labels, phase divider (scalachess port), openings (lichess chess-openings, CC0), book, endgames, clocks, engine wrapper and eval cache, `game.py` |
| `backend/pipeline.py`, `jobs.py`, `workers.py` | Analysis claiming and dedup, Mongo job queue, worker processes |
| `backend/sync/` | Chess.com PubAPI client: serial requests, ETag, backoff |
| `backend/mining/` | Mistake classification, unique-solution puzzles, motif tagger |
| `backend/practice/` | FSRS scheduling |
| `backend/stats/` | Career aggregates, skills, weakness ranking, study plan |
| `backend/api/` | Flask blueprints |
| `client/` | React 19 + Vite + React Query + react-chessboard |

## Licences of things we build on
- **python-chess** is GPL-3.0.
- **Stockfish** and **stockfish.js** (the in-browser WASM build) are GPL-3.0.
- **scalachess** is MIT; the divider port lives in `analysis/divider.py`.
- **lichess chess-openings** is CC0.
- **py-fsrs** is MIT.
- **react-chessboard** is MIT and **chess.js** is BSD-2.
- **Lichess lila / puzzler** are AGPL. Their formulas are reimplemented here, not copied.
