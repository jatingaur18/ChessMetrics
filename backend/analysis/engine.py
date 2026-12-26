"""Stockfish wrapper with a position-level eval cache.

One Evaluator owns one Stockfish process (Threads=1). Run one Evaluator per
worker process for throughput and reproducible results (PLAN.md §5.1).

Entries are White-POV dicts: {"cp": int, "mate": int|None, "pv": [uci...]}.
"cp" already folds mates in (±(MATE_CP - n)); a terminal checkmate has mate=0.
"""
import chess
import chess.engine

from .. import config
from .winpct import MATE_CP, score_to_cp


class MemoryCache:
    def __init__(self):
        self._d = {}

    def get(self, key):
        return self._d.get(key)

    def put(self, key, value):
        self._d[key] = value


class MongoCache:
    def __init__(self, db):
        self.col = db.evals

    def get(self, key):
        epd, engine_id, nodes, multipv = key
        doc = self.col.find_one({"epd": epd, "engine_id": engine_id, "nodes": nodes, "multipv": multipv})
        return doc["lines"] if doc else None

    def put(self, key, value):
        epd, engine_id, nodes, multipv = key
        self.col.update_one({"epd": epd, "engine_id": engine_id, "nodes": nodes, "multipv": multipv},
                            {"$set": {"lines": value}}, upsert=True)


class EngineDied(RuntimeError):
    """The Stockfish process crashed or stopped speaking UCI. Not the game's fault:
    callers should get a fresh Evaluator and retry the work without counting an attempt."""


def terminal_entry(board):
    if board.is_checkmate():
        return {"cp": -MATE_CP if board.turn == chess.WHITE else MATE_CP, "mate": 0, "pv": []}
    if board.is_stalemate() or board.is_insufficient_material():
        return {"cp": 0, "mate": None, "pv": []}
    return None


class Evaluator:
    def __init__(self, path=None, hash_mb=None, cache=None, engine_id=None):
        path = path or config.STOCKFISH_PATH
        if not path:
            raise RuntimeError("Stockfish not found. Run `python -m backend.scripts.get_stockfish`, "
                               "install it on PATH, or set STOCKFISH_PATH in .env.")
        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(path)
        except FileNotFoundError:
            raise RuntimeError(f"Stockfish not found at {path!r}. Fix STOCKFISH_PATH or run "
                               "`python -m backend.scripts.get_stockfish`.") from None
        self.engine.configure({"Threads": 1, "Hash": hash_mb or config.ENGINE_HASH_MB})
        self.cache = cache if cache is not None else MemoryCache()
        self.engine_id = engine_id or config.ENGINE_ID
        self.positions_searched = 0
        self.dead = False

    def close(self):
        try:
            self.engine.quit()
        except Exception:   # already dead / wedged: make sure the process is gone
            try:
                self.engine.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def evaluate(self, board, nodes, multipv=1, ply=None, game_key=None, cache=None):
        """List of up to `multipv` lines for `board`, best first.

        Cached when ply <= EVAL_CACHE_MAX_PLY (or cache=True).
        """
        term = terminal_entry(board)
        if term is not None:
            return [term]
        use_cache = cache if cache is not None else (ply is not None and ply <= config.EVAL_CACHE_MAX_PLY)
        key = (board.epd(), self.engine_id, nodes, multipv)
        if use_cache:
            hit = self.cache.get(key)
            if hit:
                return hit
        if self.dead:
            raise EngineDied("evaluator used after its engine died")
        try:
            infos = self.engine.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv, game=game_key)
        except (chess.engine.EngineTerminatedError, chess.engine.EngineError) as e:
            self.dead = True
            raise EngineDied(f"stockfish died: {e!r}") from e
        if isinstance(infos, dict):
            infos = [infos]
        lines = []
        for info in infos:
            if "score" not in info:
                continue
            s = info["score"].white()
            mate = s.mate()
            if mate == 0:  # engine saw a terminal position we didn't catch; treat as terminal
                return [terminal_entry(board) or {"cp": 0, "mate": None, "pv": []}]
            lines.append({"cp": score_to_cp(s.score(), mate), "mate": mate,
                          "pv": [m.uci() for m in info.get("pv", [])[:8]]})
        self.positions_searched += 1
        if use_cache and lines:
            self.cache.put(key, lines)
        return lines
