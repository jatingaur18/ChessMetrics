"""Explicit network operations used by the desktop workbench."""
import io
import json
import os
import re
import threading
import time
import zipfile
from urllib.parse import urlparse

import requests

from .library import import_games

_lock = threading.Lock()


def fetch(url, *, params=None, accept="application/json"):
    headers = {"User-Agent": "ChessMetrics desktop chess preparation", "Accept": accept}
    if urlparse(url).hostname in ("lichess.org", "explorer.lichess.ovh") and os.getenv("LICHESS_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["LICHESS_TOKEN"]
    with _lock:
        for attempt in range(2):
            response = requests.get(url, params=params, headers=headers, timeout=(10, 90))
            if response.status_code == 429 and not attempt:
                time.sleep(60)
                continue
            response.raise_for_status()
            return response


def scout(db, provider, player, limit):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", player):
        raise ValueError("Enter a valid username")
    limit = max(1, min(int(limit), 10000))
    if provider == "lichess":
        response = fetch(f"https://lichess.org/api/games/user/{player}", params={"max": limit},
                         accept="application/x-chess-pgn")
        return import_games(db, io.StringIO(response.content.decode("utf-8-sig")))
    if provider != "chesscom":
        raise ValueError("Unknown provider")
    base = f"https://api.chess.com/pub/player/{player.lower()}/games/"
    months = fetch(base + "archives").json()["archives"]
    pgns = []
    for url in reversed(months):
        if not url.startswith(base) or not re.fullmatch(r"\d{4}/\d{2}", url[len(base):]):
            continue
        games = sorted(fetch(url).json()["games"], key=lambda g: g["end_time"], reverse=True)
        pgns.extend(g["pgn"] for g in games if g.get("pgn") and g.get("rules") == "chess")
        if len(pgns) >= limit:
            break
    return import_games(db, io.StringIO("\n\n".join(pgns[:limit])))


def lookup(db, source, fen):
    urls = {"masters": "https://explorer.lichess.ovh/masters", "lichess": "https://explorer.lichess.ovh/lichess",
            "tablebase": "https://tablebase.lichess.ovh/standard", "cloud": "https://lichess.org/api/cloud-eval"}
    if source not in urls:
        raise ValueError("Unknown reference source")
    key = source + "|" + fen
    hit = db.execute("SELECT value FROM cache WHERE key=? AND expires>?", (key, time.time())).fetchone()
    if hit:
        return json.loads(hit[0])
    data = fetch(urls[source], params={"fen": fen}).json()
    db.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?)", (key, json.dumps(data), time.time()+86400))
    db.commit()
    return data


def study_exchange(study_id, pgn=None):
    if not re.fullmatch(r"[a-zA-Z0-9]{8}", study_id):
        raise ValueError("Enter the eight-character Lichess study ID")
    if pgn is None:
        response = fetch(f"https://lichess.org/api/study/{study_id}.pgn", accept="application/x-chess-pgn")
        return io.StringIO(response.content.decode("utf-8-sig"))
    token = os.environ.get("LICHESS_TOKEN")
    if not token:
        raise ValueError("Set LICHESS_TOKEN with study:write access to export to Lichess")
    with _lock:
        response = requests.post(f"https://lichess.org/api/study/{study_id}/import-pgn",
                                 data={"pgn":pgn}, headers={"Authorization":"Bearer "+token}, timeout=60)
        response.raise_for_status()
    return {"url":f"https://lichess.org/study/{study_id}"}


def update_twic(db):
    html = fetch("https://theweekinchess.com/twic", accept="text/html").text
    issues = sorted({int(n) for n in re.findall(r"twic(\d+)g\.zip", html, re.I)})
    if not issues:
        raise ValueError("The TWIC archive lists no PGN issues")
    last = db.execute("SELECT value FROM cache WHERE key='twic-issue'").fetchone()
    pending = [n for n in issues if n>int(last[0])] if last else issues[-1:]
    count = 0
    for n in pending:
        data = fetch(f"https://theweekinchess.com/zips/twic{n}g.zip", accept="application/zip").content
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            pgn = next((name for name in archive.namelist() if name.lower().endswith(".pgn")),None)
            if not pgn:
                raise ValueError(f"TWIC {n} contains no PGN")
            with archive.open(pgn) as source:
                count += import_games(db,io.TextIOWrapper(source,encoding="cp1252",errors="replace"))["imported"]
        db.execute("INSERT OR REPLACE INTO cache VALUES('twic-issue',?,0)",(str(n),))
        db.commit()
    return {"issue":issues[-1],"imported":count}


def entrants(link):
    url = urlparse(link)
    parts = url.path.strip("/").split("/")
    if url.hostname == "lichess.org" and len(parts)==2 and parts[0] in ("tournament","swiss") and re.fullmatch(r"[a-zA-Z0-9]{8}",parts[1]):
        endpoint = ("https://lichess.org/api/tournament/" if parts[0]=="tournament" else "https://lichess.org/api/swiss/")
        response = fetch(endpoint+parts[1]+"/results", accept="application/x-ndjson")
        players = [json.loads(line)["username"] for line in response.text.splitlines() if line.strip()]
        return {"provider":"lichess","players":players}
    if url.hostname in ("www.chess.com","chess.com") and len(parts)==2 and parts[0]=="tournament" and re.fullmatch(r"[\w-]+",parts[1]):
        data = fetch("https://api.chess.com/pub/tournament/"+parts[1]).json()
        return {"provider":"chesscom","players":[p["username"] for p in data.get("players",[])]}
    raise ValueError("Enter a Chess.com tournament or Lichess arena or Swiss URL")
