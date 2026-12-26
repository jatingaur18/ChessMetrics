import mongomock
import pytest

from backend.db import ensure_indexes


@pytest.fixture
def db():
    d = mongomock.MongoClient(tz_aware=True).db
    ensure_indexes(d)
    d.users.drop_indexes()   # mongomock can't do unique multikey indexes; real MongoDB can
    return d


@pytest.fixture
def app(db):
    from backend.app import create_app
    return create_app(db=db, testing=True)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client, db):
    """login(player_ids) -> user_id; creates a user linked to those chess accounts and logs in."""
    def _login(player_ids, primary=None):
        uid = db.users.insert_one({"linked_players": list(player_ids),
                                   "primary_player": primary or player_ids[0],
                                   "settings": {"daily_new_cards": 15}}).inserted_id
        with client.session_transaction() as s:
            s["uid"] = str(uid)
        return uid
    return _login
