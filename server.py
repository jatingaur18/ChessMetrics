import os
from bson.json_util import dumps
from dotenv import load_dotenv
from pymongo import MongoClient
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
import requests
app = Flask(__name__)

client = MongoClient(os.getenv("mongo_url"))   # or MongoDB Atlas string
db = client["chess"]
collection = db["users"]
games_collection = db["games"]

CORS(app, origins="*")

def transform_user_data(raw):
    ra = raw.get("rapid_analysis", {})
    accuracy_data = {
        "overall_avg_accuracy": ra.get("overall_avg_accuracy"),
        "avg_accuracy_per_year": ra.get("avg_accuracy_per_year", {}),
        "avg_accuracy_per_phase": ra.get("avg_accuracy_per_phase", {})
    }

    stats = raw.get("rapid_analysis", {})
    book_move = {
        "left_book_user": stats.get("left_book_user", {}),
        "left_book_opponent": stats.get("left_book_opponent", {}),
        "avg_book_moves_per_game": stats.get("avg_book_moves_per_game"),
        "blunder_positions_concat": stats.get("blunder_positions_concat", [])
    }

    CardData = {
        "avatar": raw.get("avatar"),
        "player_id": raw.get("player_id"),
        "url": raw.get("url"),
        "name": raw.get("name"),
        "username": raw.get("username"),
        "followers": raw.get("followers"),
        "country": raw.get("country"),
        "last_online": raw.get("last_online"),
        "joined": raw.get("joined"),
        "status": raw.get("status"),
        "is_streamer": raw.get("is_streamer"),
        "verified": raw.get("verified"),
        "league": raw.get("league")
    }

    move_type = {
        "movetype_percentages": stats.get("movetype_percentages", {})
    }

    opening_data = {
        "opening_percentages": stats.get("opening_percentages", {}),
        "opening_best_followups": stats.get("opening_best_followups", {})
    }

    prev_stat = {
        "win_by_type": stats.get("win_by_type", {}),
        "loss_by_type": stats.get("loss_by_type", {}),
        "opponent_bracket_stats": stats.get("opponent_bracket_stats", {})
    }

    return {
        "accuracy_data": accuracy_data,
        "book_move": book_move,
        "CardData": CardData,
        "move_type": move_type,
        "opening_data": opening_data,
        "prev_stat": prev_stat
    }



@app.route('/')
def home():
    return "Hello"

@app.route('/ratings', methods=['GET'])
def get_ratings():
    name = request.args.get("name")
    if not name:
        return dumps({"error": "Missing 'name' parameter"}), 400
    
    header = {"User-Agent": "chessapp"} 
    url = f"https://api.chess.com/pub/player/{name}/stats"
    
    res = requests.get(url, headers=header) 
    res.raise_for_status()
    res = res.json()
    rapid = res.get("chess_rapid", {})

    return rapid, 200, {"Content-Type": "application/json"}

@app.route("/games",methods=['GET'])
def get_games():
    username = request.args.get("name")
    if not username:
        return dumps({"error": "Missing 'name' parameter"}), 400
    
    latest_rapid_games = (
        games_collection
        .find(
            {
                "time_class": "rapid",
            },
            { 
                "_id": 1,
                "url": 1,
                "pgn": 1,
                "time_control": 1,
                "end_time": 1,
                "rated": 1,
                "tcn": 1,
                "uuid": 1,
                "initial_setup": 1,
                "fen": 1,
                "time_class": 1,
                "rules": 1,
                "white": 1,
                "black": 1,
                "analysis.overall_accuracy": 1
            }
        )
        .sort("end_time", -1)
        .limit(5)
    )

    # for game in latest_rapid_games:
    #     print(game["url"], game["end_time"])
    return dumps(list(latest_rapid_games)), 200, {"Content-Type": "application/json"}



@app.route('/user', methods=['GET'])
def get_user():
    name = request.args.get("name")
    if not name:
        return dumps({"error": "Missing 'name' parameter"}), 400

    user = collection.find_one({"username": name}, {"_id": 0})

    if not user:
        return dumps({"message": "User not found"}), 404

    ra = user.get("rapid_analysis", {})

    opening_percentages = ra.get("opening_percentages", {})
    sorted_openings = sorted(
        opening_percentages.items(),
        key=lambda x: x[1]["count"],
        reverse=True
    )
    top5_openings = dict(sorted_openings[:5])
    ra["opening_percentages"] = top5_openings

    opening_best_followups = ra.get("opening_best_followups", {})
    ra["opening_best_followups"] = {
        op: opening_best_followups.get(op)
        for op in top5_openings.keys()
        if op in opening_best_followups
    }

    blunders = ra.get("blunder_positions_concat", [])
    ra["blunder_positions_concat"] = blunders[:5]

    games_by_month = user.get("games_by_month", {})
    if games_by_month:
        latest_month = sorted(games_by_month.keys())[-1]
        user["games_by_month"] = {
            latest_month: games_by_month[latest_month]
        }

    def convert_to_200_brackets(old_stats):
        new_stats = {}

        for bracket, stats in old_stats.items():
            try:
                low, high = map(int, bracket.split("-"))
            except:
                continue

            new_low = (low // 200) * 200
            new_high = new_low + 199
            new_key = f"{new_low}-{new_high}"

            if new_key not in new_stats:
                new_stats[new_key] = {}

            for k, v in stats.items():
                new_stats[new_key][k] = new_stats[new_key].get(k, 0) + v

        return new_stats

    opponent_stats = ra.get("opponent_bracket_stats", {})
    ra["opponent_bracket_stats"] = convert_to_200_brackets(opponent_stats)

    user["rapid_analysis"] = ra

    data = transform_user_data(user)

    return dumps(data), 200, {"Content-Type": "application/json"}


@app.route('/user', methods=['POST'])
def create_user():
    data = request.json
    collection.insert_one(data)
    return jsonify({"status": "User added"}), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
