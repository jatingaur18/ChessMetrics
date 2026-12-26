"""Deterministic stand-ins for Stockfish so tests run anywhere."""
import chess

from backend.analysis.engine import terminal_entry
from backend.analysis.endgame import material


class FakeEvaluator:
    """Scores positions by material (100 cp per pawn), best move = first legal capture or first move.

    `overrides` maps EPD -> list of lines to force specific evals.
    """

    def __init__(self, overrides=None):
        self.overrides = overrides or {}
        self.positions_searched = 0
        self.calls = []

    def evaluate(self, board, nodes, multipv=1, ply=None, game_key=None, cache=None):
        self.calls.append((board.epd(), multipv))
        term = terminal_entry(board)
        if term is not None:
            return [term]
        if board.epd() in self.overrides:
            return self.overrides[board.epd()][:multipv]
        self.positions_searched += 1
        cp = 100 * (material(board, chess.WHITE) - material(board, chess.BLACK))
        legal = sorted(board.legal_moves, key=lambda m: (not board.is_capture(m), m.uci()))
        return [{"cp": cp, "mate": None, "pv": [m.uci()]} for m in legal[:multipv]]

    def close(self):
        pass


SCHOLARS_MATE = """[Event "t"]
[White "a"]
[Black "b"]
[Result "1-0"]
[TimeControl "600"]

1. e4 {[%clk 0:09:58]} e5 {[%clk 0:09:57]} 2. Bc4 {[%clk 0:09:50]} Nc6 {[%clk 0:09:40]}
3. Qh5 {[%clk 0:09:45]} Nf6 {[%clk 0:09:00]} 4. Qxf7# {[%clk 0:09:40]} 1-0
"""
