"""Opening names from lichess-org/chess-openings (CC0), matched by position.

Matching by EPD means transpositions resolve to the same name. We keep the
deepest named position within the first 40 plies, like scalachess OpeningDb.
"""
import csv
import functools
import io
import os
import re

import chess
import chess.pgn

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "openings")
MAX_PLIES = 40
MIN_PIECES = 20


@functools.lru_cache(maxsize=1)
def by_epd():
    table = {}
    for name in sorted(os.listdir(DATA_DIR)):
        if not name.endswith(".tsv"):
            continue
        with open(os.path.join(DATA_DIR, name), newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                game = chess.pgn.read_game(io.StringIO(row["pgn"]))
                board = game.end().board()
                table[board.epd()] = {"eco": row["eco"], "name": row["name"]}
    return table


def split_name(name):
    family, _, rest = name.partition(":")
    parts = [p.strip() for p in rest.split(",")] if rest else []
    variation = parts[0] if parts and parts[0] else None
    sub = ", ".join(parts[1:]) or None
    return family.strip(), variation, sub


def classify(boards):
    """boards[0] = start, boards[i] = after ply i. Returns opening dict or None."""
    table = by_epd()
    best = None
    for ply, board in enumerate(boards[1:MAX_PLIES + 1], start=1):
        if chess.popcount(board.occupied) < MIN_PIECES:
            break
        hit = table.get(board.epd())
        if hit:
            best = (hit, ply)
    if not best:
        return None
    hit, ply = best
    family, variation, sub = split_name(hit["name"])
    return {"eco": hit["eco"], "name": hit["name"], "family": family, "variation": variation,
            "subvariation": sub, "ply": ply, "source": "lichess-db"}


def from_headers(headers):
    """Fallback when no named position matched: Chess.com ECO / ECOUrl headers."""
    url = headers.get("ECOUrl", "")
    eco = headers.get("ECO")
    if url:
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        name = re.split(r"-\d+\.", slug)[0].replace("-", " ").strip()
        if name:
            # Longest Lichess family that prefixes the Chess.com name, for consistent grouping.
            families = sorted({split_name(v["name"])[0] for v in by_epd().values()}, key=len, reverse=True)
            norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
            fam = next((f for f in families if norm(name).startswith(norm(f))), name)
            return {"eco": eco, "name": name, "family": fam, "variation": None,
                    "subvariation": None, "ply": None, "source": "chesscom-header"}
    if eco:
        return {"eco": eco, "name": eco, "family": eco, "variation": None,
                "subvariation": None, "ply": None, "source": "eco-header"}
    return None


def is_named_position(board):
    return board.epd() in by_epd()
