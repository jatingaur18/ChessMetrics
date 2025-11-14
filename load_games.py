import os
import json
import requests
from dotenv import load_dotenv
from pymongo import MongoClient
from collections import defaultdict

load_dotenv()
connection_string = os.getenv("mongo_url")

try:
    client = MongoClient(connection_string)
    client.admin.command('ping')
    print("Connected to MongoDB successfully!")
except Exception as e:
    print("Could not connect to MongoDB: ", e)


db = client.chess
collection = db.users
games_collection = db.games


games_by_month = defaultdict(list)

def fetch_data(url):
    header = {
        "User-Agent" : "chessapp"
    }
    res = requests.get(url, headers=header)
    return res.json()

def parse_url(url):
    year_month = url[-7:]
    res = fetch_data(url)
    res = res["games"] #list of games in that month
    for game in res:
        id = games_collection.insert_one(game)
        games_by_month[year_month].append(id.inserted_id)





user = "jughead_iv"
url = f"https://api.chess.com/pub/player/{user}/games/archives"

res = fetch_data(url)
res = res["archives"]
for archive_url in res:
    parse_url(archive_url)

# jsn = json.dumps(games_by_month, indent=4)
# print(jsn)

collection.update_one({"username": user}, {"$set": {"games_by_month": games_by_month}}, upsert=True)