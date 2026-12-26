"""Chess.com PubAPI client and incremental game sync (PLAN.md §4, §9.3).

Etiquette: one request in flight per process (parallel requests get 429), a
real User-Agent, gzip, a 15 s timeout, exponential backoff on 429/5xx and
connection errors, and ETag revalidation (304 = month unchanged).

Players are keyed by the Chess.com player uuid, which the profile endpoint
does not expose; it is learned from the player's games. A player with no games
gets a provisional id `chesscom:name:<username_lower>`, migrated to the real id
(including users' linked_players) once a game shows the uuid.

Games are inserted with `$setOnInsert`, so a game already imported via the
opponent's sync (and possibly already analysed) is never overwritten.
"""
import datetime as dt
import threading
import time

import requests

from .. import config, jobs, pipeline

BASE = "https://api.chess.com/pub"
TIMEOUT = 15
MAX_RETRIES = 5
PROVISIONAL = "chesscom:name:"
UUID_SEARCH_MONTHS = 3   # newest archive months searched for the player's uuid

TERMINATIONS = {
    "checkmated": "checkmate", "resigned": "resign", "timeout": "timeout", "abandoned": "abandoned",
    "lose": "other", "agreed": "agreed", "repetition": "repetition", "stalemate": "stalemate",
    "insufficient": "insufficient", "50move": "50move", "timevsinsufficient": "timevsinsufficient",
}


class ChessComError(Exception):
    pass


class NotFound(ChessComError):
    pass


_lock = threading.Lock()   # strictly one request in flight per process
_session = None
_sleep = time.sleep        # patched in tests


def _now():
    return dt.datetime.now(dt.timezone.utc)


def session():
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update({"User-Agent": config.CHESSCOM_USER_AGENT, "Accept-Encoding": "gzip",
                          "Accept": "application/json"})
        _session = s
    return _session


def _delay(attempt, retry_after=None):
    try:
        if retry_after:
            return min(60.0, float(retry_after))
    except ValueError:
        pass
    return min(60.0, 2.0 ** attempt)


def _get(url, etag=None):
    """GET with retries. Returns the response (status 200 or 304); raises NotFound / ChessComError."""
    headers = {"If-None-Match": etag} if etag else {}
    with _lock:   # held through backoff too, so a 429 pauses every caller in this process
        for attempt in range(MAX_RETRIES + 1):
            last = attempt == MAX_RETRIES
            try:
                r = session().get(url, headers=headers, timeout=TIMEOUT)
            except (requests.ConnectionError, requests.Timeout) as e:
                if last:
                    raise ChessComError(f"{url}: {e}") from e
                _sleep(_delay(attempt))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if last:
                    raise ChessComError(f"{url}: HTTP {r.status_code}")
                _sleep(_delay(attempt, r.headers.get("Retry-After")))
                continue
            if r.status_code in (404, 410):
                raise NotFound(url)
            if r.status_code >= 400:
                raise ChessComError(f"{url}: HTTP {r.status_code}")
            return r


def fetch_profile(username):
    return _get(f"{BASE}/player/{username.lower()}").json()


def fetch_stats(username):
    try:
        return _get(f"{BASE}/player/{username.lower()}/stats").json()
    except NotFound:
        return {}


def fetch_archives(username):
    """Month URLs, oldest first."""
    return _get(f"{BASE}/player/{username.lower()}/games/archives").json().get("archives", [])


def fetch_month(url, etag=None):
    """(games, etag); games is None when the month is unchanged (304)."""
    r = _get(url, etag)
    if r.status_code == 304:
        return None, etag
    return r.json().get("games", []), r.headers.get("ETag")


# ---------------------------------------------------------------- normalization

def _side_pid(side):
    if side.get("uuid"):
        return "chesscom:" + side["uuid"]
    return PROVISIONAL + (side.get("username") or "").lower()


def _side(side):
    return {"player_id": _side_pid(side), "username": side.get("username"),
            "rating": side.get("rating"), "result": side.get("result")}


def normalize_game(raw):
    """PubAPI game JSON -> `games` doc (CONTRACTS.md), without analysis fields."""
    w, b = raw.get("white") or {}, raw.get("black") or {}
    winner = "white" if w.get("result") == "win" else "black" if b.get("result") == "win" else None
    if winner:
        code = (b if winner == "white" else w).get("result")
    else:
        code = w.get("result") or b.get("result")
    acc = raw.get("accuracies")
    return {
        "_id": "chesscom:" + raw["uuid"], "platform": "chesscom",
        "url": raw.get("url"), "pgn": raw.get("pgn"), "time_control": raw.get("time_control"),
        "time_class": raw.get("time_class"), "rules": raw.get("rules", "chess"), "rated": bool(raw.get("rated")),
        "end_time": dt.datetime.fromtimestamp(raw.get("end_time") or 0, tz=dt.timezone.utc),
        "eco_url": raw.get("eco"), "initial_setup": raw.get("initial_setup"), "fen": raw.get("fen"),
        "tcn": raw.get("tcn"),
        "white": _side(w), "black": _side(b),
        "result": {"winner": winner, "termination": TERMINATIONS.get(code, "other")},
        "chesscom_accuracies": {"white": acc.get("white"), "black": acc.get("black")} if acc else None,
    }


# ---------------------------------------------------------------- players

def _ratings(stats):
    out = {}
    for tc in ("rapid", "blitz", "bullet", "daily"):
        s = stats.get("chess_" + tc)
        if s:
            out[tc] = {"last": (s.get("last") or {}).get("rating"), "best": (s.get("best") or {}).get("rating")}
    return out


def _games_estimate(stats):
    n = 0
    for k, s in stats.items():
        if k.startswith("chess") and isinstance(s, dict):
            rec = s.get("record") or {}
            n += sum(rec.get(x, 0) for x in ("win", "loss", "draw"))
    return n or None


def _find_uuid(username_lower, archives):
    """Search the newest months for a game showing the player's uuid.

    Returns (uuid|None, display_username|None, {url: (games, etag)}) so the fetched
    months can be reused by the sync walk instead of being requested twice.
    """
    pre = {}
    for url in list(reversed(archives))[:UUID_SEARCH_MONTHS]:
        games, etag = fetch_month(url)
        pre[url] = (games, etag)
        for g in reversed(games or []):
            for color in ("white", "black"):
                s = g.get(color) or {}
                if (s.get("username") or "").lower() == username_lower and s.get("uuid"):
                    return s["uuid"], s["username"], pre
    return None, None, pre


def _migrate_provisional(db, old, new):
    for u in db.users.find({"linked_players": old}):
        linked = [new if p == old else p for p in u["linked_players"]]
        upd = {"linked_players": list(dict.fromkeys(linked))}
        if u.get("primary_player") == old:
            upd["primary_player"] = new
        db.users.update_one({"_id": u["_id"]}, {"$set": upd})
    choice = stored_history_choice(db, old)   # keep the user's "last N games" choice
    if choice:
        db.players.update_one({"_id": new, "sync.max_games": {"$exists": False}}, {"$set": {"sync.max_games": choice}})
    db.players.delete_one({"_id": old})


def _free_username(db, ul, pid):
    """Other docs holding this username: provisional ones are migrated, renamed accounts are retired."""
    for other in db.players.find({"platform": "chesscom", "username_lower": ul, "_id": {"$ne": pid}}):
        if other["_id"].startswith(PROVISIONAL):
            _migrate_provisional(db, other["_id"], pid)
        else:
            db.players.update_one({"_id": other["_id"]}, {"$set": {"username_lower": f"{ul}~{other['_id']}"}})


def _upsert_player(db, pid, display, profile, stats):
    ul = display.lower()
    _free_username(db, ul, pid)
    country = profile.get("country")
    db.players.update_one({"_id": pid}, {
        "$set": {"platform": "chesscom", "username": display, "username_lower": ul,
                 "chesscom_id": profile.get("player_id"), "url": profile.get("url"),
                 "avatar": profile.get("avatar"), "title": profile.get("title"),
                 "country": country.rstrip("/").rsplit("/", 1)[-1] if country else None,
                 "name": profile.get("name"), "ratings": _ratings(stats), "profile_fetched_at": _now()},
        "$setOnInsert": {"created_at": _now()}}, upsert=True)
    return db.players.find_one({"_id": pid})


def _identify(db, username, profile=None):
    """Fetch profile/stats/archives, work out the player id, upsert `players`.

    Returns (player_doc, stats, archives, prefetched_months).
    """
    ul = username.lower()
    profile = profile or fetch_profile(ul)
    stats = fetch_stats(ul)
    archives = fetch_archives(ul)
    known = db.players.find_one({"platform": "chesscom", "username_lower": ul})
    display, pre = profile.get("username") or username, {}
    if (known and not known["_id"].startswith(PROVISIONAL)
            and known.get("chesscom_id") in (None, profile.get("player_id"))):
        pid, display = known["_id"], known.get("username") or display
    else:
        uuid, name, pre = _find_uuid(ul, archives)
        pid = "chesscom:" + uuid if uuid else PROVISIONAL + ul
        display = name or display
    return _upsert_player(db, pid, display, profile, stats), stats, archives, pre


def ensure_player(db, username, profile=None):
    """The `players` doc for a Chess.com username (created or refreshed). Raises NotFound."""
    return _identify(db, username, profile)[0]


def _set_sync(db, pid, **fields):
    db.players.update_one({"_id": pid}, {"$set": {f"sync.{k}": v for k, v in fields.items()}})


# ---------------------------------------------------------------- sync

def _month_key(url):
    return url.rstrip("/")[-7:]   # "YYYY/MM"


def _recent_months(t=None):
    t = t or _now()
    prev = (t.replace(day=1) - dt.timedelta(days=1))
    return t.strftime("%Y/%m"), prev.strftime("%Y/%m")


def _upsert_games(db, games, offset):
    """Insert-if-absent; raise analysis_priority. `offset` = rank of games[0] among the player's games."""
    # Plain update_one per game (a month is at most a few hundred): mongomock can't run bulk_write.
    t, new = _now(), 0
    for i, raw in enumerate(games):
        if not raw.get("uuid"):
            continue
        doc = normalize_game(raw)
        gid = doc.pop("_id")
        doc["imported_at"] = t
        doc.update(pipeline.new_game_fields(doc.get("rules")))
        rank = offset + i   # 0 = this player's newest game; drives fair round-robin between users
        prio = 2 if rank < config.PRIORITY_RECENT_GAMES else 1
        res = db.games.update_one({"_id": gid}, {"$setOnInsert": doc,
                                                 "$max": {"analysis_priority": prio},
                                                 "$min": {"analysis_rank": rank}},
                                  upsert=True)
        new += res.upserted_id is not None
        if res.upserted_id is None and doc["chesscom_accuracies"]:
            # Chess.com adds accuracies later, when a player reviews the game
            db.games.update_one({"_id": gid, "chesscom_accuracies": None},
                                {"$set": {"chesscom_accuracies": doc["chesscom_accuracies"]}})
    return new


def sync_player(db, player_id=None, username=None, max_games=None, on_progress=None):
    """Import a Chess.com player's games, newest first, up to `max_games`.

    Past months already complete with a stored ETag are skipped; the current
    and previous month are always revalidated (daily games finish late,
    accuracies get added). Returns a summary dict.
    """
    if username is None:
        doc = db.players.find_one({"_id": player_id}) if player_id else None
        if doc:
            username = doc["username"]
        elif player_id and player_id.startswith(PROVISIONAL):
            username = player_id[len(PROVISIONAL):]
        else:
            raise ValueError(f"unknown player {player_id!r}")
    try:
        player, stats, archives, pre = _identify(db, username)
    except Exception as e:
        if player_id:
            _set_sync(db, player_id, status="error", last_error=str(e)[:500])
        raise
    pid = player["_id"]
    if player_id and not player_id.startswith(PROVISIONAL) and pid != player_id:
        msg = f"username {username!r} now belongs to a different account"
        _set_sync(db, player_id, status="error", last_error=msg)
        raise ChessComError(msg)
    if max_games is None:   # the player's own choice ("analyse my last N games"), else the cap
        max_games = stored_history_choice(db, pid) or (stored_history_choice(db, player_id) if player_id else None)             or config.HISTORY_MAX_GAMES
    try:
        return _sync_archives(db, pid, archives, pre, max_games, _games_estimate(stats), on_progress)
    except Exception as e:
        _set_sync(db, pid, status="error", last_error=str(e)[:500])
        raise


def _sync_archives(db, pid, archives, pre, max_games, estimate, on_progress):
    cur, prev = _recent_months()
    _set_sync(db, pid, status="running", imported=0, last_error=None,
              games_total=min(max_games, estimate) if estimate else None)
    seen = new = fetched = skipped = 0
    months = list(reversed(archives))
    for i, url in enumerate(months):
        if seen >= max_games:
            break
        month = _month_key(url)
        sid = f"{pid}:{month.replace('/', '-')}"
        state = db.sync_state.find_one({"_id": sid}) or {}
        if state.get("complete") and state.get("etag") and month < prev:
            seen += state.get("count", 0)
            skipped += 1
        else:
            games, etag = pre[url] if url in pre else fetch_month(url, state.get("etag"))
            if games is None:   # 304: unchanged since last fetch
                seen += state.get("count", 0)
                skipped += 1
                db.sync_state.update_one({"_id": sid}, {"$set": {"fetched_at": _now()}})
            else:
                games = sorted(games, key=lambda g: g.get("end_time") or 0, reverse=True)
                taken = games[:max_games - seen]
                new += _upsert_games(db, taken, seen)
                db.sync_state.update_one({"_id": sid}, {"$set": {
                    "player_id": pid, "month": month, "etag": etag, "fetched_at": _now(),
                    "count": len(taken), "complete": month < cur and len(taken) == len(games)}}, upsert=True)
                seen += len(taken)
                fetched += 1
        _set_sync(db, pid, imported=seen)
        if on_progress:
            on_progress({"player_id": pid, "month": month, "months_done": i + 1,
                         "months_total": len(months), "games": seen})
    _set_sync(db, pid, status="idle", games_total=seen, imported=seen, last_synced_at=_now(), last_error=None)
    return {"player_id": pid, "games": seen, "new": new, "months_fetched": fetched, "months_skipped": skipped,
            "max_games": max_games}


def sync_player_job(db, job, ctx):
    """Job handler for `sync_player` (payload {player_id} or {username}).

    If the user raised their history choice while this sync was running (the
    re-enqueue is a no-op for a running job), import the extra games right away.
    """
    p = job.get("payload") or {}
    result = None
    for _ in range(3):
        result = sync_player(db, player_id=(result or {}).get("player_id") or p.get("player_id"),
                             username=None if result else p.get("username"),
                             on_progress=lambda pr: jobs.heartbeat(db, job, pr))
        wanted = stored_history_choice(db, result["player_id"])
        if not wanted or wanted <= result["max_games"]:
            break
    return result


# ---------------------------------------------------------------- history choice

def parse_history_choice(value):
    """The user's "analyse my last N games" -> int in 1..HISTORY_MAX_GAMES (clamped), None if absent.

    Raises ValueError for anything that isn't a positive whole number.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError("max_games must be a positive whole number")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError("max_games must be a positive whole number") from None
    if n != value and str(n) != str(value).strip():
        raise ValueError("max_games must be a positive whole number")
    if n < 1:
        raise ValueError("max_games must be a positive whole number")
    return min(n, config.HISTORY_MAX_GAMES)


def set_history_choice(db, player_id, n):
    _set_sync(db, player_id, max_games=n)


def stored_history_choice(db, player_id):
    doc = db.players.find_one({"_id": player_id}, {"sync.max_games": 1})
    return ((doc or {}).get("sync") or {}).get("max_games")
