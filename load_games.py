import os
import json
import time
import requests
import chess.engine
from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
from analysis import analyze_game
from collections import defaultdict

load_dotenv()
connection_string = os.getenv("mongo_url")

# engine = chess.engine.SimpleEngine.popen_uci("/usr/games/stockfish")

try:
    client = MongoClient(connection_string)
    client.admin.command('ping')
    print("Connected to MongoDB")
except Exception as e:
    exit()

db = client.chess
users = db.users

query = {
    "username": "jughead_iv"
}


games_cursor = users.find_one(query)
# games = list(games_cursor)
# print(games[0])
# doc = games[0]

# def convert_objectid(o):
#     if isinstance(o, ObjectId):
#         return str(o)
#     raise TypeError(f"Type {type(o)} not serializable")


# print(games_cursor[list(games_cursor["games_by_month"].keys())[-1]])
# print(json.dumps(games_cursor["games_by_month"][list(games_cursor["games_by_month"].keys())[-1]], default=convert_objectid, indent=2))

# with open("rapid.json", "r") as f:
#     data = json.load(f)
# print(data)

# users.update_one(
#     {"username": "jughead_iv"},
#     {"$set": {"rapid_analysis": data}}
# )


# print(json.dumps(result, indent=2))
# if len(games) == 0:
#     engine.quit()
#     exit()

# for i, game in enumerate(games, 1):
#     game_id = game.get("_id")
#     uuid = game.get("uuid", "unknown")

#     pgn = game.get("pgn")

#     if not pgn:
#         games_collection.update_one(
#             {"_id": game_id},
#             {"$set": {"analysed": True, "analysis": {"error": "missing_pgn"}}}
#         )
#         continue

#     try:
#         analysis_data = analyze_game(engine, pgn)

#         games_collection.update_one(
#             {"_id": game_id},
#             {"$set": {"analysis": analysis_data, "analysed": True}}
#         )

#         print(f"Game {uuid} analysed and saved.")

#     except Exception as e:
#         games_collection.update_one(
#             {"_id": game_id},
#             {"$set": {"analysed": True, "analysis": {"error": str(e)}}}
#         )

# engine.quit()
# print("Engine closed")