"""Repertoire coverage, opponent reports and persistent recall cards."""
import datetime as dt
import json
from collections import defaultdict

import chess
from fsrs import Card

from backend.practice.srs import now_utc, rating_for, scheduler
from .library import player_match, position, search


def repertoire(study):
    side = study["kind"]
    if side not in ("white", "black"):
        raise ValueError("Choose a White or Black repertoire")
    positions = {}
    for chapter in study["chapters"]:
        nodes = chapter["nodes"]
        for node in nodes:
            board = chess.Board(node["fen"])
            if board.turn != (side == "white"):
                positions.setdefault(position(board), dict(fen=node["fen"], own=False, moves=[],
                                                           comment=node.get("comment","")))
        for node in nodes[1:]:
            parent = nodes[node["parent"]]
            board = chess.Board(parent["fen"])
            key = position(board)
            entry = positions.setdefault(key, dict(fen=parent["fen"], own=board.turn == (side == "white"),
                                                   moves=[], comment=parent.get("comment", "")))
            if node["uci"] not in entry["moves"]:
                entry["moves"].append(node["uci"])
    return positions


def report(db, study, opponent=""):
    positions = repertoire(study)
    other = "black" if study["kind"] == "white" else "white"
    holes, branches, deviations = [], [], []
    for entry in positions.values():
        args = {"fen": entry["fen"], "exact_"+other: opponent}
        rows = search(db, args, reference=True)
        total = sum(row["games"] for row in rows)
        for row in rows:
            board = chess.Board(entry["fen"])
            move = board.parse_uci(row["move"])
            san = board.san(move)
            board.push(move)
            item = {**row, "san": san, "fen": entry["fen"], "next": board.fen(),
                    "frequency": row["games"] / total, "comment": entry["comment"]}
            if entry["own"]:
                if row["move"] != entry["moves"][0]:
                    deviations.append(item)
            else:
                branches.append(item)
                if position(board) not in positions:
                    holes.append(item)
    def ranked(items):
        return sorted(items, key=lambda item: (-item["games"], -item["frequency"]))
    return dict(holes=ranked(holes), branches=ranked(branches), deviations=ranked(deviations))


def next_card(db, study, deadline=None, keys=None):
    cards = {r["position"]: r for r in db.execute("SELECT * FROM cards WHERE study=?", (study["id"],))}
    cutoff = now_utc()
    if deadline:
        cutoff = max(cutoff, dt.datetime.combine(dt.date.fromisoformat(deadline), dt.time.max, dt.timezone.utc))
    due = []
    for key, entry in repertoire(study).items():
        if not entry["own"] or (keys is not None and key not in keys):
            continue
        card = cards.get(key)
        reviewed = card and card["answer"] == entry["moves"][0]
        if not reviewed or dt.datetime.fromisoformat(card["due"]) <= cutoff:
            # With a deadline, still prefer unseen material over future reviews.
            priority = card["due"] if reviewed else now_utc().isoformat()
            due.append((priority, entry))
    if not due:
        return None
    entry = min(due, key=lambda item: item[0])[1]
    return {"fen": entry["fen"], "answer": entry["moves"][0]}


def grade(db, study, fen, move):
    key = position(chess.Board(fen))
    entry = repertoire(study).get(key)
    if not entry or not entry["own"]:
        raise ValueError("Position is no longer in this repertoire")
    answer = entry["moves"][0]
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT state,answer FROM cards WHERE study=? AND position=?", (study["id"], key)).fetchone()
    card = Card.from_dict(json.loads(row["state"])) if row and row["answer"] == answer else Card()
    correct = move == answer
    card, _ = scheduler.review_card(card, rating_for(correct))
    db.execute("INSERT OR REPLACE INTO cards VALUES(?,?,?,?,?)",
               (study["id"], key, answer, json.dumps(card.to_dict()), card.due.isoformat()))
    db.commit()
    return dict(correct=correct, answer=answer, due=card.due.isoformat())


def dossier(db, player):
    groups = defaultdict(list)
    for side in ("white", "black"):
        clause, values = player_match(side,player)
        rows = db.execute(f"""SELECT eco, count(*) AS games, min(date) AS first, max(date) AS latest,
            sum(result=?) AS wins, sum(result='1/2-1/2') AS draws, avg({side}elo) AS rating
            FROM games WHERE {clause} GROUP BY eco ORDER BY games DESC""",
            ("1-0" if side == "white" else "0-1", *values))
        groups[side].extend(dict(row) for row in rows)
    return groups
