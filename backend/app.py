"""Flask application factory.

    flask --app backend.app run            # dev
    gunicorn 'backend.app:create_app()'    # prod (Linux)
"""
import datetime as dt
import importlib
import logging

from flask import Flask
from flask_cors import CORS

from . import config
from .api.common import JSONProvider
from .db import ensure_indexes, get_db

BLUEPRINTS = [
    "backend.api.auth:bp",       # /api/auth/*, /api/me
    "backend.api.games:bp",      # /api/sync*, /api/games*
    "backend.api.stats:bp",      # /api/stats/*, /api/weaknesses, /api/plan
    "backend.api.practice:bp",   # /api/practice/*, /api/mistakes
]


def create_app(db=None, testing=False):
    app = Flask(__name__)
    app.json_provider_class = JSONProvider
    app.json = JSONProvider(app)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.COOKIE_SECURE,
        PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30),
        TESTING=testing,
    )
    CORS(app, origins=[config.FRONTEND_ORIGIN], supports_credentials=True)

    if db is not None:
        from . import db as dbmod
        dbmod.set_db(db)
    if not testing:
        ensure_indexes(get_db())

    for path in BLUEPRINTS:
        mod, attr = path.split(":")
        app.register_blueprint(getattr(importlib.import_module(mod), attr))

    @app.get("/api/health")
    def health():
        return {"ok": True, "analysis_version": config.ANALYSIS_VERSION}

    logging.basicConfig(level=logging.INFO)
    return app
