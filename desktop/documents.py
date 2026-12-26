"""Transactional BSON collections for the career pipeline in a desktop SQLite file.

The pipeline uses PyMongo's query and update language. Evaluate it with the same
in-process implementation used by the backend contract suite. SQLite owns
durability, identity constraints and cross-process write serialization.
"""
from contextlib import closing
import sqlite3

from bson import BSON
from bson.codec_options import CodecOptions
from mongomock import MongoClient
from pymongo.errors import DuplicateKeyError

OPTIONS = CodecOptions(tz_aware=True)
NATURAL_KEYS = {
    "jobs": ("key",), "evals": ("epd","engine_id","nodes","multipv"),
    "srs_cards": ("user_id","mistake_id"), "players": ("platform","username_lower"),
}


def key_bytes(fields, doc):
    if fields and all(k in doc and not isinstance(doc[k], dict) for k in fields):
        return BSON.encode({k:doc[k] for k in fields})
    return None


class Documents:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS documents (
              collection TEXT, id BLOB, lookup BLOB, body BLOB NOT NULL,
              PRIMARY KEY(collection,id), UNIQUE(collection,lookup))""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=60)

    def __getattr__(self, name):
        return Collection(self, name)

    def __getitem__(self, name):
        return Collection(self, name)


class Collection:
    WRITES = {"insert_one","update_one","update_many","replace_one","find_one_and_update","delete_one","delete_many"}
    READS = {"find","find_one","distinct","count_documents"}

    def __init__(self, db, name):
        self.db, self.name = db, name

    def __getattr__(self, method):
        if method not in self.WRITES | self.READS:
            raise AttributeError(method)
        def call(*args, **kwargs):
            return self.execute(method,args,kwargs)
        return call

    def execute(self, method, args, kwargs):
        writing = method in self.WRITES
        selector = (args[1] if len(args)>1 else {}) if method=="distinct" else (args[0] if args else {})
        natural = NATURAL_KEYS.get(self.name)
        where, values = "collection=?", [self.name]
        indexed = key_bytes(("_id",), selector)
        lookup = key_bytes(natural,selector)
        if method=="insert_one":
            where += " AND 0"
        elif indexed is not None:
            where += " AND id=?"
            values.append(indexed)
        elif lookup is not None:
            where += " AND lookup=?"
            values.append(lookup)
        elif isinstance(selector.get("_id"),dict) and "$in" in selector["_id"]:
            ids = selector["_id"]["$in"]
            where += " AND id IN ("+",".join("?" for _ in ids)+")"
            values.extend(BSON.encode({"_id":i}) for i in ids)
        with closing(self.db.connect()) as sql, sql:
            if writing:
                sql.execute("BEGIN IMMEDIATE")
            snapshot = MongoClient(tz_aware=True).career[self.name]
            previous = {}
            for doc_id, body in sql.execute("SELECT id,body FROM documents WHERE "+where, values):
                snapshot.insert_one(BSON(body).decode(OPTIONS))
                if writing:
                    previous[doc_id] = body
            result = getattr(snapshot,method)(*args,**kwargs)
            if writing:
                try:
                    for doc in snapshot.find():
                        identity = BSON.encode({"_id":doc["_id"]})
                        body = BSON.encode(doc)
                        old = previous.pop(identity,None)
                        if old == body:
                            continue
                        idx = key_bytes(natural,doc)
                        if old is None:
                            sql.execute("INSERT INTO documents VALUES(?,?,?,?)",(self.name,identity,idx,body))
                        else:
                            sql.execute("UPDATE documents SET lookup=?,body=? WHERE collection=? AND id=?",
                                        (idx,body,self.name,identity))
                    sql.executemany("DELETE FROM documents WHERE collection=? AND id=?",
                                    [(self.name,identity) for identity in previous])
                except sqlite3.IntegrityError as exc:
                    raise DuplicateKeyError(str(exc)) from exc
            return result
