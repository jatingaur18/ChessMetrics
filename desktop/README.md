# ChessMetrics for Windows

Launch ChessMetrics and choose **Import PGN** in the database window. Double-click a game to open its board. Play a different move to create a variation, then choose **Save to study**. Select a White or Black repertoire as the study type to enable coverage reports and spaced repetition in Preparation.

Each database is a SQLite file under `%LOCALAPPDATA%\ChessMetrics\Libraries`. Close the application before copying a database for backup. Use **Study properties → Export study PGN** for annotated interchange. The offline installer includes the React client, Python service, native Stockfish and the WebView2 offline installer.

**Board** starts native Stockfish automatically. The evaluation bar follows the current position and flips with the board. The Engine tab shares the live search and lets you pause it, change its limits or insert a variation.

**Player career** opens the website's dashboards, game reviews, analysis board, openings, phases, tactics, endgames, time analysis, mistakes, practice and study plan inside the app. Choose a player from an imported PGN library or import online games by username. A local worker analyses games and mines exercises. Career history and practice progress are stored in `career.db` in the Libraries folder. Desktop players have their own local history.

### Build from source

Use Windows x64 with Node, Python, a Rust Windows toolchain and the Tauri v2 CLI. Run these commands from the repository root in PowerShell.

```powershell
python -m venv venv
venv\Scripts\python -m pip install -r req.txt
venv\Scripts\python -m backend.scripts.get_stockfish
npm.cmd --prefix client ci
npm.cmd --prefix client run build:desktop
venv\Scripts\python -m desktop.package_windows --tauri
```

For a source checkout, `venv\Scripts\python -m desktop.server` opens the built workbench in the system browser. Add `--home <directory>` to use a separate collection of libraries. The service binds to a random loopback port and requires a per-launch token for database operations.

### Optional research sources

- **Scout online** imports the requested recent Chess.com or Lichess games. **Analyse recent games** starts a separate local engine job. Offline reports use the games already in the selected library.
- **Reference database updates** imports TWIC directly onto the computer. Enable the weekly option separately for each library. A scheduled check runs while the library is open.
- Set `LICHESS_TOKEN` for authenticated Lichess API operations. Uploading chapters requires a token with `study:write` and an existing destination study. Its visibility and membership control access to the shared link.
- Set `CHESSMETRICS_SECOND_ENGINE` to the absolute path of a local UCI executable for secondary analysis. For Maia predictions, use Lc0 and set `CHESSMETRICS_MAIA_DIR` to a directory with rating-labelled weights such as `maia-1500.pb.gz`. Predictions combine observed frequencies (80%) with the closest rating model's first choice (20%). They use the model alone when the library has no matching games.
- Import a Lichess puzzle CSV with its header in Preparation to drill by opening tag. The board's tablebase drills require a connection and a position with seven pieces or fewer.
