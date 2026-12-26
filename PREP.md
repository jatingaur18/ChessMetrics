# ChessMetrics for Preparation: Gap Analysis

ChessMetrics today looks **backwards**: it engine-analyses a player's whole career, finds weaknesses, and drills their own mistakes. Preparation looks **forwards**. A player gets ready for a specific opponent, event, or opening, then checks that they still remember the prep.

This document covers five things:
1. How serious players prepare with ChessBase and En Croissant.
2. What ChessMetrics already has that prep can build on.
3. Everything that is missing, grouped by area and ranked by priority.
4. A suggested order of work.
5. Whether to become a desktop app that competes with ChessBase, and how to price it (§7).

---

## 1. How the prep tools are used

### 1.1 ChessBase (commercial, Windows, the professional standard)

A typical professional prep loop:

| Step | What the player does | ChessBase feature |
|---|---|---|
| Scout the opponent | Open the opponent's games, see what they play with each colour, how they score, and their recent changes | **Player dossier**, player search in the **Mega / Online database** (millions of OTB games) |
| Find the likely line | Filter the opponent's games into a move tree. Where do they go, and how often? | **Opening tree / reference** built from any database, filtered by player |
| Compare with my repertoire | Check where the opponent's tree meets my repertoire, and find the first position I don't know | **Repertoire database**, repertoire scan ("show games relevant to my repertoire") |
| Go deep | Analyse the critical position with engines, branch variations, and write comments | Variation tree editor, annotations (`!`, `?!`, `+=`, comments, arrows and coloured squares), **deep analysis** and multiple engines, **Let's Check** (shared cloud evaluations) |
| Look for a novelty | Find a move that isn't in the database but holds up with the engine | Reference search marks the point where a line leaves known games (TN) |
| Study model games | Read strong players' games in the same structure | Position, material and pawn-structure search; game annotations |
| Save it | Keep the prep as a file of annotated lines that grows over the years | `.cbh` databases, repertoire files, training questions |
| Recall it | Quiz yourself on the lines before the game | Training questions, replay training ("guess the move") |

What makes ChessBase valuable for prep: **a huge reference database, fast position search, a variation editor, and a repertoire you can compare against any player.**

### 1.2 En Croissant (free, open-source GPL-3, desktop on Tauri)

En Croissant is a modern, free take on the same workflow. The parts most relevant to us:

| Feature | How it is used for prep |
|---|---|
| **Account import** (Lichess / Chess.com) | Pulls the player's own online games into a local database |
| **Reference databases** | Imports PGN, or downloads curated collections such as Caissabase or Lumbras into a local SQLite database |
| **Opening explorer** | Move tree with stats from a local database, the Lichess online database, and Lichess Masters |
| **Position search** | "Which games reached this position?", across a whole database |
| **Analysis board with a variation tree** | Branches, comments, NAG symbols and arrows; several engines at once (local Stockfish/Lc0, Lichess cloud eval) |
| **Repertoire files plus Practice** | Build a repertoire as a file, then train it with **spaced repetition**, moving whichever side the repertoire is for |
| **Player stats / insights** | Openings and results for any imported player |
| **Files by type** | Repertoire, game, tournament, and puzzle files kept in a local library |

Closely related web tools that players combine with these:
- **OpeningTree.com**: builds the move tree of *any* Chess.com or Lichess username. This is the standard way to scout an online opponent.
- **Chessable**: repertoire courses drilled with spaced repetition (MoveTrainer).
- **Lichess Studies**: shared, annotated chapters of variations.

### 1.3 Where ChessMetrics can win

ChessBase and En Croissant show **what** an opponent plays. Neither tells you **where the opponent goes wrong**, because neither engine-analyses the opponent's whole career. ChessMetrics already does exactly that for a connected player. Pointing the same pipeline at an opponent gives a prep dossier these tools can't produce:
- "Scores 38% against the Sicilian with Black."
- "Accuracy drops by 15 points after move 25 when under 2 minutes on the clock."
- "Misplays IQP middlegames."
- "Has never faced 6.h3 in the Najdorf."

---

## 2. What ChessMetrics already has to build on

| Existing piece | Where | Reuse for prep |
|---|---|---|
| Chess.com + Lichess sync (serial, ETag, backoff) | `backend/sync/` | Sync an **opponent's** games without a verified account |
| Per-move facts for every game (`game_moves`) | `backend/analysis/game.py`, CONTRACTS.md | Build move trees and position stats with no extra engine work |
| Shared, de-duplicated games | PLAN.md §9.3 | An opponent who is also a user costs nothing extra |
| Opening names (lichess chess-openings) + polyglot book | `backend/analysis/openings.py`, `book.py` | Tag repertoire lines; find where a game left book |
| Opening stats by family and variation | `/stats/openings`, `OpeningsPage.jsx` | Starting point, but it is a table, not a move tree |
| Weakness ranking, skills, time, endgames | `backend/stats/` | Run on the opponent to produce the dossier |
| FSRS spaced repetition | `backend/practice/srs.py` | Reuse it directly for **repertoire training** |
| In-browser Stockfish 18, MultiPV up to 3 | `client/src/lib/engine.js`, `EnginePanel.jsx` | Analysis while building prep |
| Analysis board: load FEN/PGN, play moves, copy PGN | `AnalysisPage.jsx`, `lib/line.js` | Basis for the prep editor. Today it holds **one line only**, with no branches and no saving |
| Player switcher (connected accounts) | `PlayerSwitcher.jsx` | Extend it to "scouted players" |

---

## 3. What is missing

Priority: **P0** = needed before the product can honestly be called a prep tool. **P1** = expected by serious users. **P2** = advanced, or differentiating later on.

### 3.1 Analysis board → prep editor

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| A1 | **Variation tree**: branches, sidelines, promote a variation, delete from here | P0 | `lib/line.js` is a flat array. It needs a tree of nodes (`{id, parent, children[], move, fen}`) and a PGN writer/parser that handles nested `( … )` |
| A2 | **Annotations**: move NAGs (`! ? !! ?? !? ?!`), position NAGs (`= += ± +- ∞`), text comments | P0 | Saved in PGN as `{comment}` and `$n` |
| A3 | **Drawn arrows and highlighted squares** saved with the position | P1 | PGN `[%cal …]` / `[%csl …]`, the same tags Lichess and Chess.com export |
| A4 | **Save and load** analysis as server-side documents (a "study" or "file") | P0 | Today nothing persists. Copy-to-clipboard is the only output |
| A5 | **Studies / chapters**: group many lines in one file, like Lichess Studies or En Croissant files | P1 | Types: `repertoire`, `prep` (for one opponent), `model-games`, `notes` |
| A6 | **PGN export/import** of whole studies, with variations and comments | P0 | So users can move prep to and from ChessBase, En Croissant and Lichess |
| A7 | **Engine improvements**: infinite analysis, depth and time controls, threat mode ("what if I pass?"), more than 3 lines, pin an engine line into the tree as a variation | P1 | Partly there. Needs a "send line to tree" action and a null-move threat view |
| A8 | **Lichess cloud eval** lookup (`/api/cloud-eval`) before running the local engine | P1 | Instant deep evals for common positions; free API |
| A9 | **Server-side deep analysis on demand** for one position (depth 30+, MultiPV 5) | P2 | Reuse the worker pool and the `evals` cache; queue a `deep_position` job |
| A10 | **Second engine (Lc0 / Maia)** | P2 | Maia predicts *human* moves at a given rating, which helps guess what an opponent will actually play |
| A11 | **Tablebase probe** for 7 pieces or fewer (Lichess tablebase API, or local Syzygy) | P1 | Shows a perfect result, DTZ and DTM in endgame positions |

### 3.2 Opening explorer

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| E1 | **Move-by-move explorer for the user's own games**: for each position, moves played, games, W/D/L, average accuracy, average eval change | P0 | Data is already in `game_moves`. Needs a position key (Zobrist hash, or FEN without the move clocks) and a `positions` aggregate |
| E2 | **Explorer for any player** (opponent tree, OpeningTree-style), filtered by colour, time class, date range, and rated only | P0 | Same code as E1, run on a scouted player |
| E3 | **Lichess Masters and Lichess online database** tabs (Lichess explorer API, filtered by rating band and speed) | P1 | Shows "what humans play here" and "what GMs play here". Cache responses and respect rate limits |
| E4 | **Reference database explorer** (see §3.3) | P2 | Local OTB tree, like ChessBase's reference |
| E5 | **Transposition handling**: stats per position, not per move order | P0 | Comes free when the key is the position hash |
| E6 | **Novelty / out-of-book marker**: "your game left the masters database here"; "this move has never been played against this opponent" | P1 | Compare the tree with E3 or E4 |
| E7 | **Explorer side panel on every board** (analysis, game review, repertoire) | P1 | One reusable `<Explorer fen=…>` component |

### 3.3 Reference game database (OTB and master games)

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| R1 | **Import PGN collections** (TWIC weekly files, Lichess elite database, Caissabase, the user's own PGNs) into a `ref_games` collection, separate from analysed `games` | P2 | Stream-parse with python-chess. No engine pass by default |
| R2 | **Game search**: player, event, date, ECO, result, Elo range, colour | P2 | Mongo indexes on the header fields |
| R3 | **Position search**: exact position across all reference games | P2 | Multikey index of position hashes per game, or a separate `ref_positions` collection (bigger, but fast) |
| R4 | **Material and pawn-structure search** ("IQP positions", "Carlsbad structure") | P2 | Store a pawn-structure signature per ply; it powers "model games for this structure" |
| R5 | **FIDE / OTB player identity**: link a scouted player to their FIDE ID and OTB games | P2 | Many prep targets are OTB opponents who have no online account |
| R6 | **Weekly auto-update** (TWIC) | P2 | A sync job like the Chess.com one |

### 3.4 Repertoire

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| P1 | **Repertoire builder**: one tree per colour (or several named repertoires), edited in the prep editor (A1–A2), with the chosen move marked at each of the player's turns | P0 | `repertoires` collection holding a move tree; import from PGN (A6) |
| P2 | **Generate a starter repertoire from the user's own games**: their most-played move at each node, plus that move's score and accuracy | P1 | Uses E1; the user then edits it |
| P3 | **Repertoire trainer with spaced repetition**: the app plays the opponent's moves, the user must find their repertoire move, and FSRS schedules each position | P0 | Reuse `practice/srs.py` and the PracticePage UI. One card per (repertoire, position at the user's turn) |
| P4 | **Coverage / holes report**: opponent replies the repertoire doesn't answer, weighted by how often they are played at the user's rating (E3) or by an opponent (E2) | P0 | "You have no answer to 3…Bb4 (played in 14% of games at 1600–1800)." |
| P5 | **Deviation report**: games where the user left their own repertoire (or the opponent did), with the eval cost | P1 | Join `game_moves` with the repertoire tree; link to the game review |
| P6 | **Repertoire health check with the engine**: flag lines whose eval is worse than X for the repertoire side | P1 | Batch job over leaf and branch positions; uses the `evals` cache |
| P7 | **Repertoire performance**: score, accuracy and eval when leaving book, per repertoire line (from real games) | P1 | Partly exists per opening name; needs to be keyed to the repertoire nodes instead |
| P8 | **Model games per line**: strong games (reference DB or Masters) that reached the line's end position | P2 | Uses R3 or E3 |
| P9 | **Repertoire PGN export** for ChessBase, En Croissant, Chessable and Lichess | P0 | Part of A6 |

### 3.5 Opponent preparation (the main differentiator)

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| O1 | **Scout any username** (Chess.com or Lichess) without them signing up. A read-only "scouted player" sits next to the user's own accounts | P0 | The sync and dedup code already supports shared `players`. Needs a quota per user and `scouted_by` ownership in `users` |
| O2 | **Light vs full analysis choice**: the tree and stats need no engine; the weakness dossier does. Let the user choose "last N games analysed" | P0 | Engine time is the main cost (PLAN.md §15). Default to 200 recent games, analysed at a lower priority than users' own games |
| O3 | **Opponent dossier page**: ratings and activity; repertoire by colour (E2); score and accuracy per opening; weaknesses (phase, time trouble, endgame type, tactical motifs missed); recent changes ("started playing the Caro-Kann last month") | P0 | Reuses `backend/stats/` almost as is, run on the scouted player |
| O4 | **Prep path**: walk *my* repertoire and *their* tree together, and show the likely line(s) and the first position where either side's knowledge runs out | P0 | The core prep screen. A ranked list of "most likely positions you'll reach", each with my notes, their stats and the engine eval |
| O5 | **Exploit suggestions**: openings they score badly in or play inaccurately in, a sideline they've never faced, structures where their accuracy drops; each with a link to model games and a training deck | P1 | Combines the dossier's weaknesses with E3 frequencies |
| O6 | **Head-to-head**: previous games between the two players, with reviews | P1 | Query the shared `games` |
| O7 | **Prep sheet**: a one-page printable or exportable summary for one opponent (likely lines, key ideas, notes, time-management tendencies) | P1 | Print CSS and PDF export; an attachment on the prep study |
| O8 | **Targeted drill**: turn the prep path into a temporary SRS deck that is due before the game date | P1 | P3 with a deadline-aware schedule ("cram mode" before the game, then fold into the normal deck) |
| O9 | **Human-move prediction**: Maia at the opponent's rating, mixed with their own move frequencies, to rank their likely replies at each node | P2 | A10 + E2 |
| O10 | **Event mode**: add a tournament (manual list, or a Chess.com/Lichess tournament or Swiss link), scout every entrant, open the prep for tomorrow's pairing | P2 | Lichess has a tournament API; Chess.com PubAPI has tournament endpoints |

### 3.6 Training beyond own mistakes

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| T1 | **Play out a position** against the engine at a chosen strength (Stockfish `UCI_Elo` / skill level, or Maia) from any prep position | P1 | Practises the middlegame that comes out of the opening, not only the moves |
| T2 | **Guess-the-move / replay training** on model games or annotated studies | P2 | ChessBase replay training. Score each guess against the engine eval |
| T3 | **Endgame drills from tablebase positions** linked to the user's endgame weaknesses | P2 | A11 + existing `endgames` stats |
| T4 | **Puzzles from the opponent's mistakes** in the line you expect: "this is what they get wrong; learn to punish it" | P1 | Run `backend/mining/` on the scouted player, filtered to positions reachable from the prep path |
| T5 | **Opening-specific puzzles**: own and opponent mistakes, plus themed puzzles (Lichess puzzle DB, CC0) filtered by opening | P1 | Lichess puzzles carry opening tags |

### 3.7 Organisation, collaboration, interop

| # | Missing feature | Pri | Notes |
|---|---|---|---|
| C1 | **Library**: folders and tags for studies, repertoires and prep files; search by name | P1 | |
| C2 | **Sharing**: read-only link to a study or repertoire; coach/student sharing | P2 | Session auth already exists; add `shared_with` / `public_token` |
| C3 | **Lichess Study import/export** through the Lichess API (OAuth already supported) | P2 | Many players already keep prep in Lichess Studies |
| C4 | **Notes on any position**, attached to the position hash, shown wherever that position appears (game review, explorer, repertoire) | P1 | ChessBase-style "position knowledge"; very useful in practice |
| C5 | **Offline / desktop use** | P2 | En Croissant's main advantage. A PWA cache of repertoires and the WASM engine covers most of it |

---

## 4. Data model additions (sketch)

These follow the PLAN.md §9.1 rule: shared facts are kept apart from personal state.

| Collection | Scope | Shape (short) |
|---|---|---|
| `positions` | shared, derived | `{_id: pos_hash, player_id, color, moves: {uci: {n, w, d, l, acc_sum, eval_loss_sum}}}`, rebuilt from `game_moves` (E1, E2) |
| `studies` | personal | `{_id, owner, type: repertoire\|prep\|model\|notes, title, color?, opponent_player_id?, event_date?, chapters: [{name, start_fen, tree}], tags, updated_at}` (A4, A5, P1) |
| `tree` (inside a study) | n/a | Nodes `{id, parent, uci, san, fen_hash, nags[], comment, shapes[], is_main}`. Stored flat as a list for easy patching |
| `rep_cards` | personal | Like `srs_cards`, keyed by `(study_id, node_id)` (P3, O8) |
| `position_notes` | personal | `{owner, pos_hash, text, updated_at}` (C4) |
| `scouts` | personal | `{owner, player_id, depth: tree\|analysed, max_games, created_at}`, which drives O1/O2 quotas |
| `ref_games` / `ref_positions` | shared | Reference database (R1–R4) |
| `explorer_cache` | shared, TTL | Cached Lichess explorer, cloud-eval and tablebase responses (E3, A8, A11) |

New API areas: `/api/explorer`, `/api/studies`, `/api/repertoires/:id/{coverage,deviations,train}`, `/api/scouts`, `/api/prep/:opponent`, `/api/notes`.

New pages: **Explorer**, **Library** (studies and repertoires), **Repertoire trainer**, **Scout / Opponent dossier**, **Prep** (the prep path and prep sheet).

---

## 5. Suggested order of work

| Phase | Scope | Result |
|---|---|---|
| **1. Prep editor** | A1, A2, A4, A6 (tree, annotations, save, PGN in/out) | The board can hold real prep. Everything else depends on it |
| **2. Explorer** | E1, E2, E5, E7, then E3 and A8 | Position-based trees for me, any opponent, and Lichess/Masters |
| **3. Repertoire** | P1, P3, P4, P9, then P2, P5 | Build, train (FSRS), and find holes |
| **4. Opponent prep** | O1, O2, O3, O4, O6 | Scout, dossier, and prep path: the feature that sets ChessMetrics apart |
| **5. Polish for serious users** | A3, A7, A11, E6, O5, O7, O8, T1, T4, C1, C4 | Feature parity with what En Croissant users expect, plus exploit-driven prep |
| **6. Reference database** | R1–R6, P8, E4, T2 | ChessBase-style OTB research |
| **7. Advanced** | A9, A10, O9, O10, T3, T5, C2, C3, C5 | Maia prediction, event mode, sharing, offline |

---

## 6. Licensing and terms notes

- **Lichess APIs** (explorer, masters, cloud eval, tablebase, puzzles) are free, but rate-limited. Send a User-Agent, cache responses, and make one request at a time. The Lichess game and puzzle databases are **CC0**.
- **Chess.com PubAPI**: scouting other usernames uses the same public endpoints and rules as PLAN.md §4 (serial requests, ETag). Scouted data is public, but don't present it as Chess.com's own analysis.
- **TWIC** is free to download. Check its terms before **redistributing** it from our servers. Caissabase and Lumbras have their own terms.
- **En Croissant** is GPL-3. ChessMetrics already ships GPL components (python-chess, Stockfish), so taking ideas is fine, and code reuse is possible if the GPL obligations are met.
- **ChessBase** formats (`.cbh`, `.cbv`) are proprietary. Interoperate through **PGN** only.
- **Maia** weights are GPL-3. **Syzygy** tablebases are free to use.

---

## 7. Desktop app strategy and pricing

**The idea:** ship ChessMetrics as a desktop app that analyses games on the user's own laptop, and position it as a ChessBase competitor.

**Verdict:** going desktop is a good move, mostly because it removes the biggest cost: server time spent running Stockfish (PLAN.md §15). Don't sell it as "a cheaper ChessBase", though. ChessBase's real advantage is its curated database of millions of games and years of trust among titled players. Compete on what it lacks:
- automatic analysis of a player's whole career
- opponent weakness dossiers (§3.5)
- training from your own mistakes
- a modern interface

### 7.1 Why desktop fits prep

| Benefit | Why it matters |
|---|---|
| **Almost no cost per user** | The laptop runs the engine, so a generous free tier costs nothing and scouting opponents (O1/O2) has no quota problem |
| **Faster where prep needs speed** | Multi-core native Stockfish, Lc0 on the user's GPU, and searching a large game database (R1–R4) is quick on a local disk |
| **Privacy** | Prep files never leave the machine, which serious players care about |
| **Familiar** | ChessBase, En Croissant and Scid are all desktop apps; prep users already work this way |
| **Better for Chess.com rate limits** | Each user syncs from their own IP, so requests are no longer funnelled through one server |

Costs of going desktop: installers, auto-updates, three operating systems, piracy, and code signing (an Apple developer account at $99/yr plus a Windows signing certificate, roughly $100–$500 a year in total).

### 7.2 Two things to settle first

1. **The GPL licence.** Not legal advice; check with someone who knows licensing before choosing a business model.
   - The backend imports **python-chess (GPL-3)**. Running it on our own server doesn't count as distributing it. Shipping it inside an installer does, so the whole app would have to be GPL.
   - **Stockfish** runs as a separate engine process, so it can be bundled as long as we provide its source.
   - The options:
     - **Open-source app, paid services.** Make the app GPL (like En Croissant) and charge for cloud sync, database updates, and cloud analysis.
     - **Closed app.** Replace python-chess with a permissively licensed library. chess.js (BSD) already does this job on the client. Some MIT-licensed Rust crates also exist.
2. **The stack changes.**

   | Today (web) | Desktop |
   |---|---|
   | React + Vite client | Kept almost entirely, wrapped in **Tauri** (what En Croissant uses) |
   | Flask API | Bundled Python sidecar process, or ported to Rust (Tauri commands) over time |
   | MongoDB (doesn't suit a desktop app; its SSPL licence also makes bundling awkward) | **SQLite** (one file per library, easy backup) |
   | Mongo job queue and worker processes | Local worker pool sized to the CPU cores, with a "use N cores" setting |
   | Session auth and Chess.com ownership check | Not needed locally. Keep an optional account only for cloud features and licence checks |

**Middle path:** keep the website, but run the analysis in the user's browser with the Stockfish WASM build we already ship (`client/src/lib/engine.js`). Multi-threaded WASM needs the COOP/COEP headers. This gets most of the cost savings with no installer. Desktop still wins for large reference databases and Lc0. One way to do both: build the desktop app first and keep the web version as a free, limited front door.

### 7.3 What the market charges

| Product | Price |
|---|---|
| ChessBase 18 / '26 | program alone €199.90, Starter €249.90, Mega €349.90 (includes Mega Database and 1 year of Premium), Premium €499.90 (adds the Magazine and Corr Database) |
| ChessBase India | much lower regional prices (CB18 Mega Pack around ₹11,499) |
| En Croissant, Scid vs PC, Lichess | free |
| Chess.com Diamond | around $99/yr (older figure; not confirmed for 2026) |

### 7.4 Suggested pricing

| Tier | Price | What's included |
|---|---|---|
| **Free** | $0 | Local analysis of your own games, analysis board with variations (A1–A2), explorer of your own games (E1), PGN import/export (A6). It has to match En Croissant, or people will just use that |
| **Pro** | **$6/mo or $49/yr**, or a **$129 perpetual licence** with 1 year of updates | Opponent scouting and dossiers (O1–O8), prep path and prep sheets, repertoire trainer and coverage reports (P1–P7), puzzles from your mistakes, career insights |
| **Pro + Cloud** | about $9/mo or $79/yr | Sync across devices, a weekly-updated reference database (R6, licence terms permitting), cloud deep analysis (A9), a mobile companion |
| **Coach** | about $19/mo | Shared repertoires and student dashboards for around 10 students (C2) |

Pricing principles:
- **Offer both a subscription and a perpetual licence.** Desktop buyers expect to pay once, and many chess players dislike subscriptions. The "perpetual with 1 year of updates" model (as JetBrains and Sublime use) brings people back to pay for upgrades.
- **Use regional pricing**, for example ₹1,499–1,999 a year in India. ChessBase's own India prices show how large that market is.
- **Ongoing services justify a subscription.** Cloud sync, database updates and deep analysis earn recurring revenue because they cost us something to run. Local features alone don't support one.
- **Start with online-first club players and coaches**, roughly 1400–2200. ChessBase is entrenched with GMs, and scouting opponents' online accounts is our strongest pull with club players.

### 7.5 Effect on the roadmap (§5)

- Do the **platform switch first**: Tauri shell, SQLite storage, local worker pool. Doing it before Phase 1 avoids building studies, explorer and repertoire storage on MongoDB and then migrating them.
- **C5 (offline / desktop) stops being P2.** It becomes the foundation.
- **A9 (server deep analysis) mostly goes away.** Deep analysis runs locally; a cloud version is only for the Pro + Cloud tier.
- **The reference database (Phase 6) becomes more realistic.** Local disk and SQLite handle millions of games well, which closes the gap with ChessBase's biggest strength.

Sources for §7.3: [ChessBase shop](https://shop.chessbase.com/fr/categories/40), [ChessBase '26 Premium](https://shop.chessbase.com/en/products_id/9349), [New in Chess](https://newinchess.com/chessbase), [ChessBase India](https://shop.chessbase.in/products/chessbase-18-mega-pack-cb18-mega-2025-cb-account-6-cbm-editions), [Chess.com Premium plans](https://support.chess.com/en/articles/8562418-what-does-each-level-of-membership-get-me). Prices were checked in November 2026 and change often, so check them again before setting ours.
