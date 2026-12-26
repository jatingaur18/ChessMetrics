"""A library is a portable SQLite database. Game PGNs are immutable source records."""
import hashlib
import codecs
import io
import json
import sqlite3

import chess
import chess.pgn


SCHEMA = """
CREATE TABLE IF NOT EXISTS games(
 id INTEGER PRIMARY KEY, digest TEXT UNIQUE, pgn TEXT NOT NULL,
 white TEXT COLLATE NOCASE, black TEXT COLLATE NOCASE, event TEXT COLLATE NOCASE,
 date TEXT, eco TEXT, result TEXT, whiteelo INTEGER, blackelo INTEGER);
CREATE TABLE IF NOT EXISTS positions(
 position TEXT, game INTEGER REFERENCES games, ply INTEGER, move TEXT,
 material TEXT, pawns TEXT, PRIMARY KEY(game,ply)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_position ON positions(position,move,game);
CREATE INDEX IF NOT EXISTS by_pawns ON positions(pawns,game);
CREATE INDEX IF NOT EXISTS by_material ON positions(material,game);
CREATE INDEX IF NOT EXISTS by_white ON games(white);
CREATE INDEX IF NOT EXISTS by_black ON games(black);
CREATE INDEX IF NOT EXISTS by_date ON games(date);
CREATE TABLE IF NOT EXISTS studies(
 id INTEGER PRIMARY KEY, title TEXT, kind TEXT, folder TEXT, tags TEXT, revision INTEGER, chapters TEXT);
CREATE TABLE IF NOT EXISTS cards(study INTEGER, position TEXT, answer TEXT, state TEXT, due TEXT,
 PRIMARY KEY(study,position));
CREATE TABLE IF NOT EXISTS notes(position TEXT PRIMARY KEY, body TEXT);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, players TEXT);
CREATE TABLE IF NOT EXISTS identities(game INTEGER, side TEXT, fide TEXT, PRIMARY KEY(game,side));
CREATE INDEX IF NOT EXISTS by_fide ON identities(fide);
CREATE TABLE IF NOT EXISTS profiles(player TEXT COLLATE NOCASE PRIMARY KEY,fide TEXT);
CREATE TABLE IF NOT EXISTS puzzles(id TEXT PRIMARY KEY,fen TEXT,answer TEXT,rating INTEGER,tags TEXT,opening TEXT);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def initialize(path):
    db = connect(path)
    try:
        version = db.execute("pragma user_version").fetchone()[0]
        if version not in (0, 1, 2, 3):
            raise ValueError("This library requires a newer ChessMetrics version")
        db.execute("pragma journal_mode=WAL")
        db.executescript(SCHEMA)
        if version == 1:
            for row in db.execute("SELECT id,pgn FROM games"):
                record_ids(db, row["id"], chess.pgn.read_headers(io.StringIO(row["pgn"])))
        db.execute("PRAGMA user_version=3")
        db.commit()
    finally:
        db.close()


def position(board):
    return " ".join(board.fen(en_passant="legal").split()[:4])


def signatures(board):
    material = ",".join(str(len(board.pieces(piece, color))) for color in chess.COLORS
                        for piece in range(1, 6))
    pawns = f"{board.pawns & board.occupied_co[chess.WHITE]:x}/{board.pawns & board.occupied_co[chess.BLACK]:x}"
    return material, pawns


def pgn_games(stream):
    while (game := chess.pgn.read_game(stream)) is not None:
        if game.errors:
            yield None, str(game.errors[0])
        elif game.headers.is_chess960() or type(game.board()) is not chess.Board:
            yield None, "Unsupported chess variant"
        elif not game.board().is_valid():
            yield None, "Invalid starting position"
        elif not game.variations and all(v in ("?", "*", "????.??.??") for v in game.headers.values()):
            yield None, "Missing PGN headers and moves"
        else:
            yield game, None


def pgn_text(stream):
    prefix = stream.read(4)
    stream.seek(0)
    encoding = "utf-8-sig"
    if prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    else:
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        try:
            while block := stream.read(65536):
                decoder.decode(block)
            decoder.decode(b"", final=True)
        except UnicodeDecodeError:
            encoding = "cp1252"
        stream.seek(0)
    return io.TextIOWrapper(stream, encoding=encoding)


def record_ids(db, game_id, headers):
    for side in ("White", "Black"):
        fide = headers.get(side + "FideId", "")
        if fide.isdigit() and int(fide):
            db.execute("INSERT OR REPLACE INTO identities VALUES(?,?,?)", (game_id,side.lower(),fide))


def import_games(db, stream):
    count = duplicates = skipped = 0
    errors = []
    for index, (game, error) in enumerate(pgn_games(stream), 1):
        if error:
            skipped += 1
            if len(errors) < 20:
                errors.append(f"Game {index}: {error}")
            continue
        pgn = str(game)
        digest = hashlib.sha256(pgn.encode()).hexdigest()
        h = game.headers
        def elo(key):
            value = h.get(key, "")
            return int(value) if value.isascii() and value.isdigit() else None
        cur = db.execute("INSERT INTO games VALUES(NULL,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(digest) DO NOTHING",
                         (digest, pgn, *(h.get(key, "") for key in
                          ("White", "Black", "Event", "Date", "ECO", "Result")), elo("WhiteElo"), elo("BlackElo")))
        if cur.rowcount == 0:
            duplicates += 1
            continue
        record_ids(db, cur.lastrowid, h)
        board = game.board()
        def occurrences():
            for ply, move in enumerate(game.mainline_moves()):
                yield position(board), cur.lastrowid, ply, move.uci(), *signatures(board)
                board.push(move)
            yield position(board), cur.lastrowid, game.end().ply() - game.ply(), "", *signatures(board)
        db.executemany("INSERT INTO positions VALUES(?,?,?,?,?,?)", occurrences())
        count += 1
        if count % 32 == 0:
            db.commit()
    db.commit()
    return dict(imported=count, duplicates=duplicates, skipped=skipped, errors=errors)


HEADERS = "white black result event date eco whiteelo blackelo".split()


def search(db, args, reference=False):
    clauses, params = [], []
    for field in ("white", "black", "event", "eco"):
        if args.get(field):
            clauses.append(f"instr(lower({field}), lower(?)) > 0")
            params.append(args[field])
    for side in ("white","black"):
        if player := args.get("exact_"+side):
            clause, values = player_match(side,player)
            clauses.append(clause)
            params.extend(values)
    if args.get("head") and args.get("opponent"):
        clauses.append("((white=? AND black=?) OR (black=? AND white=?))")
        params.extend([args["head"],args["opponent"]]*2)
    if args.get("player"):
        clauses.append("(white=? OR black=?)")
        params.extend([args["player"]] * 2)
    if args.get("fide"):
        clauses.append("games.id IN (SELECT game FROM identities WHERE fide=?)")
        params.append(args["fide"])
    for field, op, key in [("date", ">=", "after"), ("date", "<=", "before"), ("result", "=", "result"),
                           ("whiteelo", ">=", "whiteMin"), ("blackelo", ">=", "blackMin"),
                           ("whiteelo", "<=", "whiteMax"), ("blackelo", "<=", "blackMax")]:
        if args.get(key):
            clauses.append(f"{field}{op}?")
            params.append(args[key])
    source = "games"
    ply = "0"
    if args.get("fen"):
        board = chess.Board(args["fen"])
        mode = args.get("match", "position")
        values = dict(zip(("position", "material", "pawns"), (position(board), *signatures(board))))
        if mode not in values:
            raise ValueError("Unknown position search")
        source += " JOIN positions p ON p.game=games.id"
        clauses.append(f"p.{mode}=?")
        params.append(values[mode])
        if args.get("move"):
            clauses.append("p.move=?")
            params.append(args["move"])
        ply = "min(p.ply)"
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    if reference:
        if not args.get("fen"):
            raise ValueError("Select a position first")
        rows = db.execute(f"""SELECT move, count(*) AS games, sum(result='1-0') AS white,
            sum(result='0-1') AS black, sum(result='1/2-1/2') AS draws FROM
            (SELECT DISTINCT id,move,result FROM {source}{where}) WHERE move!=''
            GROUP BY move ORDER BY games DESC, move""", params)
    else:
        sort = args.get("sort", "date")
        sort = sort if sort in HEADERS else "date"
        direction = "ASC" if args.get("order") == "asc" else "DESC"
        rows = db.execute(f"SELECT id,{','.join(HEADERS)},{ply} AS ply FROM {source}{where} "
                          f"GROUP BY id ORDER BY {sort} {direction},id LIMIT 101 OFFSET ?",
                          [*params, max(0, int(args.get("offset", 0)))])
    result = [dict(row) for row in rows]
    if reference and db.execute("SELECT 1 FROM sqlite_master WHERE name='quality'").fetchone():
        quality = db.execute(f"""SELECT p.move,round(avg(q.accuracy),1) AS accuracy,
            round(avg(q.loss)) AS loss FROM {source} JOIN quality q ON q.game=p.game AND q.ply=p.ply
            {where} GROUP BY p.move""",params)
        by_move = {r["move"]:dict(r) for r in quality}
        for item in result:
            item.update(by_move.get(item["move"],{}))
    return result


def player_match(side, name):
    if side not in ("white","black"):
        raise ValueError("Invalid player colour")
    return (f"({side}=? OR games.id IN (SELECT game FROM identities JOIN profiles USING(fide) "
            "WHERE profiles.player=? AND identities.side=?))", [name,name,side])


def chapter(game):
    nodes = []
    def visit(node, board, parent, san="", uci=""):
        index = len(nodes)
        nodes.append(dict(parent=parent, fen=board.fen(), san=san, uci=uci, comment=node.comment,
                          prefix=getattr(node, "starting_comment", ""), nags=sorted(node.nags)))
        for child in node.variations:
            move = child.move
            notation = board.san(move)
            board.push(move)
            visit(child, board, index, notation, move.uci())
            board.pop()
    visit(game, game.board(), None)
    return dict(headers=dict(game.headers), nodes=nodes)


def game_from_chapter(data):
    nodes = data["nodes"]
    root = chess.pgn.Game(headers=data["headers"])
    root.setup(chess.Board(nodes[0]["fen"]))
    entries = []
    for index, node in enumerate(nodes):
        if index:
            parent = node["parent"]
            if not isinstance(parent, int) or not 0 <= parent < index:
                raise ValueError("Invalid variation parent")
            board = chess.Board(nodes[parent]["fen"])
            move = board.parse_uci(node["uci"])
            board.push(move)
            if position(board) != position(chess.Board(node["fen"])):
                raise ValueError("Variation position does not match its move")
            entry = entries[parent].add_variation(move)
            entry.starting_comment = node.get("prefix", "")
        else:
            entry = root
        entry.comment = node.get("comment", "")
        entry.nags.update(int(n) for n in node.get("nags", []))
        entries.append(entry)
    return root


def parse_chapters(stream):
    chapters = []
    for game, error in pgn_games(stream):
        if error:
            raise ValueError(error)
        chapters.append(chapter(game))
    if not chapters:
        raise ValueError("No games in PGN")
    return chapters


def load_study(db, study_id):
    row = db.execute("SELECT * FROM studies WHERE id=?", (study_id,)).fetchone()
    if row is None:
        raise ValueError("Study not found")
    return {**dict(row), "chapters": json.loads(row["chapters"])}


def save_study(db, data):
    title = data["title"].strip()
    if not title or not data["chapters"]:
        raise ValueError("A study needs a name and a chapter")
    kind = data.get("kind", "study")
    if kind not in ("study", "white", "black", "prep", "model", "notes"):
        raise ValueError("Invalid study type")
    chapters = [chapter(game_from_chapter(c)) for c in data["chapters"]]
    fields = (title, kind, data.get("folder", ""), data.get("tags", ""), json.dumps(chapters))
    if study_id := data.get("id"):
        cur = db.execute("UPDATE studies SET title=?,kind=?,folder=?,tags=?,chapters=?,revision=revision+1 "
                         "WHERE id=? AND revision=?", (*fields, study_id, data["revision"]))
        if not cur.rowcount:
            raise ValueError("Study changed in another window. Save as a new study to keep these edits.")
    else:
        study_id = db.execute("INSERT INTO studies(title,kind,folder,tags,chapters,revision) "
                              "VALUES(?,?,?,?,?,1)", fields).lastrowid
    db.commit()
    return load_study(db, study_id)
