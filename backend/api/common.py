"""Helpers shared by every API blueprint: session user, player scoping, JSON."""
import datetime as dt
import functools

from bson import ObjectId
from flask import abort, g, jsonify, request, session
from flask.json.provider import DefaultJSONProvider

from ..db import get_db


class JSONProvider(DefaultJSONProvider):
    def default(self, o):
        if isinstance(o, dt.datetime):
            if o.tzinfo is None:
                o = o.replace(tzinfo=dt.timezone.utc)
            return o.isoformat()
        if isinstance(o, ObjectId):
            return str(o)
        return super().default(o)


def error(status, message):
    resp = jsonify({"error": message})
    resp.status_code = status
    return resp


def login_user(user_id):
    session.clear()
    session["uid"] = str(user_id)
    session.permanent = True


def logout_user():
    session.clear()


def current_user():
    if "user" in g:
        return g.user
    uid = session.get("uid")
    g.user = get_db().users.find_one({"_id": ObjectId(uid)}) if uid and ObjectId.is_valid(uid) else None
    return g.user


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **k):
        if current_user() is None:
            return error(401, "login required")
        return fn(*a, **k)
    return wrapper


def resolve_player(arg="player"):
    """The chess account a request is about: ?player=<player_id>, default the user's primary.

    Only accounts linked to the logged-in user are allowed (403 otherwise).
    """
    user = current_user()
    if user is None:
        abort(error(401, "login required"))
    pid = request.args.get(arg) or user.get("primary_player")
    if not pid or pid not in user.get("linked_players", []):
        abort(error(403, "not your account"))
    return pid


def page_args(default_size=20, max_size=100):
    try:
        page = max(1, int(request.args.get("page", 1)))
        size = min(max_size, max(1, int(request.args.get("page_size", default_size))))
    except ValueError:
        abort(error(400, "bad paging parameters"))
    return page, size
