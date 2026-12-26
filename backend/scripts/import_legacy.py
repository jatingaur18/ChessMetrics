"""One-off: copy games from the v1 database (raw Chess.com docs in `chess.games`)
into the v2 schema, so they don't have to be re-downloaded.

    python -m backend.scripts.import_legacy --source-db chess

Games are upserted by Chess.com uuid like a normal sync, so running it twice,
or alongside a sync, is harmless. Old v1 analysis is discarded; the v2 workers
re-analyse everything. Players are created from the games' usernames.
"""
import argparse

from pymongo import MongoClient

from .. import config, pipeline
from ..db import ensure_indexes, get_db
from ..sync.chesscom import normalize_game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-url", default=config.MONGO_URL)
    ap.add_argument("--source-db", default="chess")
    a = ap.parse_args()

    src = MongoClient(a.source_url)[a.source_db]
    dst = get_db()
    ensure_indexes(dst)
    seen = new = 0
    for raw in src.games.find({"uuid": {"$exists": True}}, {"_id": 0, "analysis": 0, "analysed": 0}):
        seen += 1
        doc = normalize_game(raw)
        doc.setdefault("analysis_priority", 1)
        doc.setdefault("analysis_rank", pipeline.LEGACY_RANK)
        doc.update(pipeline.new_game_fields(doc.get("rules")))
        res = dst.games.update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
        new += res.upserted_id is not None
        for color in ("white", "black"):
            side = doc[color]
            if side.get("player_id") and side.get("username"):
                dst.players.update_one(
                    {"_id": side["player_id"]},
                    {"$setOnInsert": {"platform": "chesscom", "username": side["username"],
                                      "username_lower": side["username"].lower(), "sync": {"status": "idle"}}},
                    upsert=True)
    print(f"scanned {seen} legacy games, inserted {new} new")


if __name__ == "__main__":
    main()
