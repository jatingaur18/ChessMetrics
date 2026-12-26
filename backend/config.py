"""Runtime settings, read once from the environment (.env is loaded if present)."""
import os
import shutil

from dotenv import load_dotenv

load_dotenv()


def _int(name, default):
    return int(os.getenv(name, default))


MONGO_URL = os.getenv("MONGO_URL", os.getenv("mongo_url", "mongodb://localhost:27017"))
MONGO_DB = os.getenv("MONGO_DB", "chessmetrics")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"

# Chess.com PubAPI etiquette: identify yourself with contact info.
CHESSCOM_USER_AGENT = os.getenv("CHESSCOM_USER_AGENT", "ChessMetrics/2.0 (contact: set CHESSCOM_USER_AGENT)")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINES_DIR = os.path.join(ROOT, "engines")   # filled by `python -m backend.scripts.get_stockfish`


def _find_stockfish():
    """$STOCKFISH_PATH, then `stockfish` on PATH, then a binary under ./engines."""
    if os.getenv("STOCKFISH_PATH"):
        return os.getenv("STOCKFISH_PATH")
    if shutil.which("stockfish"):
        return shutil.which("stockfish")
    for dirpath, _, files in os.walk(ENGINES_DIR):
        for f in sorted(files):
            if f.lower().startswith("stockfish") and (f.lower().endswith(".exe") or "." not in f):
                return os.path.join(dirpath, f)
    return None


STOCKFISH_PATH = _find_stockfish()
ENGINE_HASH_MB = _int("ENGINE_HASH_MB", 64)
ENGINE_RECYCLE_GAMES = _int("ENGINE_RECYCLE_GAMES", 5000)   # restart Stockfish after this many games
ENGINE_MAX_CRASHES = 3   # a game/job that kills the engine this often is failed normally (poison pill)

# Analysis budget (PLAN.md §5.1). Nodes, not depth: reproducible across machines.
PASS1_NODES = _int("PASS1_NODES", 250_000)
PASS1_NODES_FAST = _int("PASS1_NODES_FAST", 120_000)   # bullet / blitz
PASS2_NODES = _int("PASS2_NODES", 1_500_000)
# Mining's first search per mistake (MultiPV 3, for the puzzle's accepted answers). With a
# node limit, fewer lines = deeper lines: MultiPV 3 @ 1.0M reaches the same depth as the
# old MultiPV 5 @ 1.5M (~17.8 vs 17.6 plies) in 2/3 of the time. Defaults to 2/3 of PASS2_NODES.
ACCEPT_NODES = _int("ACCEPT_NODES", PASS2_NODES * 2 // 3)
MAX_REFINE_PER_GAME = _int("MAX_REFINE_PER_GAME", 12)  # MultiPV-2 checks for Great/Brilliant
# Moves pass 1 flags (>= 5 Win% lost) get both positions re-searched at this budget, so a
# shallow search's noise doesn't show up as a false inaccuracy. 0 disables the re-check.
RECHECK_NODES = _int("RECHECK_NODES", 500_000)
EVAL_CACHE_MAX_PLY = _int("EVAL_CACHE_MAX_PLY", 24)    # later positions rarely repeat

# Bumping this makes every game eligible for re-analysis exactly once.
ANALYSIS_VERSION = 3   # 3: Chess.com V2 cutoffs, WintrChess Great/Brilliant, deep re-check
ENGINE_ID = os.getenv("ENGINE_ID", "sf19")

# Default history cap per newly connected player (PLAN.md §15.4).
HISTORY_MAX_GAMES = _int("HISTORY_MAX_GAMES", 2000)   # hard cap, and the default when a player never chose
HISTORY_DEFAULT_CHOICE = 100                           # pre-selected option on the connect page
PRIORITY_RECENT_GAMES = _int("PRIORITY_RECENT_GAMES", 100)

BOOK_PATH = os.getenv("BOOK_PATH", os.path.join(os.path.dirname(os.path.dirname(__file__)), "openings", "Book.bin"))
PUZZLE_DB_PATH = os.getenv("PUZZLE_DB_PATH", "")  # optional lichess_db_puzzle.csv(.zst)
