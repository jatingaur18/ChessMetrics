"""Auth and account endpoints (PLAN.md §3, CONTRACTS.md "Auth and account").

Chess.com ownership is proven by a short code the user puts in their profile
Location (or Name) field; Chess.com OAuth is gated, so it is not used yet.
Lichess PKCE is an optional second provider.
"""
import base64
import datetime as dt
import hashlib
import os
import re
import secrets
from urllib.parse import urlencode

import requests
from flask import Blueprint, redirect, request, session, url_for

from .. import config, jobs, pipeline
from ..db import get_db
from ..sync import chesscom
from .common import current_user, error, login_required, login_user, logout_user

bp = Blueprint("auth", __name__)

CODE_TTL = dt.timedelta(minutes=15)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I
USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")

LICHESS = "https://lichess.org"
LICHESS_CLIENT_ID = os.getenv("LICHESS_CLIENT_ID", "chessmetrics")   # Lichess accepts any client_id


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _username():
    u = ((request.get_json(silent=True) or {}).get("username") or "").strip()
    return u if USERNAME_RE.match(u) else None


def me_payload(db, user):
    linked = user.get("linked_players", [])
    docs = {p["_id"]: p for p in db.players.find({"_id": {"$in": linked}})}
    players = []
    for pid in linked:
        p = docs.get(pid, {})
        players.append({"player_id": pid, "platform": p.get("platform", pid.split(":", 1)[0]),
                        "username": p.get("username"), "avatar": p.get("avatar"), "title": p.get("title"),
                        "ratings": p.get("ratings", {}), "sync": p.get("sync")})
    return {"user_id": str(user["_id"]), "primary_player": user.get("primary_player"), "players": players,
            "history": {"max": config.HISTORY_MAX_GAMES, "default": config.HISTORY_DEFAULT_CHOICE}}


def link_player(db, player_id, method):
    """Find or create the user owning `player_id`, record the verification, log in. Returns the user.

    If nobody owns the account yet and someone is logged in, it is added to that user.
    """
    user = db.users.find_one({"linked_players": player_id}) or current_user()
    if user is None:
        uid = db.users.insert_one({"linked_players": [], "primary_player": None, "verifications": [],
                                   "settings": {"daily_new_cards": 15}, "created_at": _now()}).inserted_id
        user = db.users.find_one({"_id": uid})
    upd = {"$addToSet": {"linked_players": player_id},
           "$push": {"verifications": {"player_id": player_id, "method": method, "at": _now()}}}
    if not user.get("primary_player"):
        upd["$set"] = {"primary_player": player_id}
    db.users.update_one({"_id": user["_id"]}, upd)
    login_user(user["_id"])
    return db.users.find_one({"_id": user["_id"]})


def _history_choice():
    """Optional `max_games` in the JSON body ("analyse my last N games"). Raises ValueError."""
    return chesscom.parse_history_choice((request.get_json(silent=True) or {}).get("max_games"))


def _after_chesscom_link(db, player_id, max_games=None):
    if max_games:
        chesscom.set_history_choice(db, player_id, max_games)
    jobs.enqueue(db, "sync_player", f"sync:{player_id}", {"player_id": player_id}, priority=5)
    db.players.update_one({"_id": player_id, "sync.status": {"$ne": "running"}}, {"$set": {"sync.status": "queued"}})
    pipeline.enqueue_unmined_for_player(db, player_id)   # games already imported via opponents' syncs


# ---------------------------------------------------------------- Chess.com

@bp.post("/api/auth/chesscom/start")
def chesscom_start():
    username = _username()
    if not username:
        return error(400, "invalid username")
    db = get_db()
    code = "CM-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
    expires = _now() + CODE_TTL
    db.verifications.delete_many({"username_lower": username.lower()})
    db.verifications.insert_one({"_id": code, "username_lower": username.lower(), "expires_at": expires})
    return {"code": code, "expires_at": expires,
            "instructions": f"Put {code} in the Location field of your Chess.com profile "
                            "(Settings > Profile), save, then click Verify. You can remove it afterwards."}


@bp.post("/api/auth/chesscom/verify")
def chesscom_verify():
    username = _username()
    if not username:
        return error(400, "invalid username")
    try:
        max_games = _history_choice()
    except ValueError as e:
        return error(400, str(e))
    db = get_db()
    v = db.verifications.find_one({"username_lower": username.lower(), "expires_at": {"$gt": _now()}},
                                  sort=[("expires_at", -1)])
    if v is None:
        return error(400, "no active verification code; start again")
    try:
        profile = chesscom.fetch_profile(username)
    except chesscom.NotFound:
        return error(404, "Chess.com user not found")
    except chesscom.ChessComError:
        return error(502, "Chess.com is not responding; try again")
    fields = " ".join(str(profile.get(k) or "") for k in ("location", "name")).upper()
    if v["_id"] not in fields:
        return error(400, f"code {v['_id']} not found in your profile Location yet")
    try:
        player = chesscom.ensure_player(db, username, profile=profile)
    except chesscom.ChessComError:
        return error(502, "Chess.com is not responding; try again")
    user = link_player(db, player["_id"], "location_code")
    db.verifications.delete_one({"_id": v["_id"]})
    _after_chesscom_link(db, player["_id"], max_games)
    return {"user": me_payload(db, user)}


@bp.post("/api/auth/dev-login")
def dev_login():
    """Skip verification. Only when DEV_LOGIN=1."""
    if os.getenv("DEV_LOGIN") != "1":
        return error(404, "not found")
    username = _username()
    if not username:
        return error(400, "invalid username")
    try:
        max_games = _history_choice()
    except ValueError as e:
        return error(400, str(e))
    db = get_db()
    player = db.players.find_one({"platform": "chesscom", "username_lower": username.lower()})
    if player is None:
        try:
            player = chesscom.ensure_player(db, username)
        except chesscom.NotFound:
            return error(404, "Chess.com user not found")
        except chesscom.ChessComError:
            return error(502, "Chess.com is not responding; try again")
    user = link_player(db, player["_id"], "dev")
    _after_chesscom_link(db, player["_id"], max_games)
    return {"user": me_payload(db, user)}


# ---------------------------------------------------------------- Lichess (optional)

def _lichess_redirect_uri():
    return os.getenv("LICHESS_REDIRECT_URI") or url_for("auth.lichess_callback", _external=True)


@bp.get("/api/auth/lichess/login")
def lichess_login():
    """OPTIONAL provider: Lichess OAuth (PKCE, S256, no registration).

    Only links the account and its identity (`lichess:<id>`); Lichess games are not imported yet.
    """
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    session["lichess_pkce"] = {"verifier": verifier, "state": state}
    return redirect(f"{LICHESS}/oauth?" + urlencode({
        "response_type": "code", "client_id": LICHESS_CLIENT_ID, "redirect_uri": _lichess_redirect_uri(),
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state}))


@bp.get("/api/auth/lichess/callback")
def lichess_callback():
    """OPTIONAL provider: exchange the code, read /api/account, link `lichess:<id>`."""
    pkce = session.pop("lichess_pkce", None)
    if not pkce or request.args.get("state") != pkce["state"] or not request.args.get("code"):
        return error(400, "invalid OAuth state")
    try:
        tok = requests.post(f"{LICHESS}/api/token", timeout=15, data={
            "grant_type": "authorization_code", "code": request.args["code"],
            "code_verifier": pkce["verifier"], "redirect_uri": _lichess_redirect_uri(),
            "client_id": LICHESS_CLIENT_ID})
        tok.raise_for_status()
        access = tok.json()["access_token"]
        acct = requests.get(f"{LICHESS}/api/account", timeout=15, headers={"Authorization": f"Bearer {access}"})
        acct.raise_for_status()
        acct = acct.json()
        try:   # we only needed the identity; don't keep the token alive
            requests.delete(f"{LICHESS}/api/token", timeout=5, headers={"Authorization": f"Bearer {access}"})
        except requests.RequestException:
            pass
    except (requests.RequestException, KeyError, ValueError):
        return error(502, "Lichess login failed")
    db = get_db()
    pid = "lichess:" + acct["id"]
    db.players.update_one({"_id": pid}, {
        "$set": {"platform": "lichess", "username": acct.get("username"),
                 "username_lower": (acct.get("username") or acct["id"]).lower(), "title": acct.get("title")},
        "$setOnInsert": {"created_at": _now()}}, upsert=True)
    link_player(db, pid, "oauth")
    return redirect(config.FRONTEND_ORIGIN + "/")


# ---------------------------------------------------------------- session

@bp.post("/api/auth/logout")
def logout():
    logout_user()
    return {"ok": True}


@bp.get("/api/me")
@login_required
def me():
    return me_payload(get_db(), current_user())
