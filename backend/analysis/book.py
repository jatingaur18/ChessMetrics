"""Book-move detection: a contiguous prefix of the game.

A move is "book" if the position after it is a named opening position or the
played move is in the polyglot book (weight >= MIN_WEIGHT). Once either side
leaves book, nothing later counts as book.
"""
import os
import threading

import chess
import chess.polyglot

from .. import config
from . import openings

MIN_WEIGHT = 2
_local = threading.local()


def _reader():
    if not hasattr(_local, "reader"):
        path = config.BOOK_PATH
        _local.reader = chess.polyglot.open_reader(path) if path and os.path.exists(path) else None
    return _local.reader


def in_polyglot(board_before, move):
    reader = _reader()
    if reader is None:
        return False
    try:
        return any(e.move == move and e.weight >= MIN_WEIGHT for e in reader.find_all(board_before))
    except (IndexError, ValueError):
        return False


def book_prefix_length(boards, moves):
    """Number of leading plies that are book moves."""
    n = 0
    for i, move in enumerate(moves):
        if openings.is_named_position(boards[i + 1]) or in_polyglot(boards[i], move):
            n += 1
        else:
            break
    return n
