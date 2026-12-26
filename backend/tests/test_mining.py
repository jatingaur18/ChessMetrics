"""Puzzle mining: motif detectors, puzzle lines, mine_game_job."""
import datetime as dt
import os

import chess
import pytest

from backend.analysis.winpct import MATE_CP
from backend.mining import mine, motifs, puzzles
from backend.tests.fakes import FakeEvaluator

# Philidor's legacy: 1.Qg8+ Rxg8 2.Nf7# (queen sacrifice into a smothered mate)
PHILIDOR = "3r3k/6pp/7N/3Q4/8/8/8/6K1 w - - 0 1"
PHILIDOR_LINE = ["d5g8", "d8g8", "h6f7"]
# Black to move; ...Rd8?? walks into Philidor's legacy
PRE_PHILIDOR = "2r4k/6pp/7N/3Q4/8/8/8/6K1 b - - 0 1"
START = chess.STARTING_FEN


def epd(fen, *moves):
    b = chess.Board(fen)
    for u in moves:
        b.push_uci(u)
    return b.epd()


def philidor_overrides():
    return {
        epd(PHILIDOR): [{"cp": MATE_CP - 2, "mate": 2, "pv": PHILIDOR_LINE},
                        {"cp": 0, "mate": None, "pv": ["d5d8"]}],
        epd(PHILIDOR, "d5g8", "d8g8"): [{"cp": MATE_CP - 1, "mate": 1, "pv": ["h6f7"]},
                                        {"cp": -400, "mate": None, "pv": ["h6g8"]}],
    }


def row(ply, fen, uci, judgement="blunder", loss=30.0, best_uci=None, phase="middlegame"):
    b = chess.Board(fen)
    m = chess.Move.from_uci(uci)
    return {"ply": ply, "color": "white" if b.turn else "black", "san": b.san(m), "uci": uci,
            "fen_before": fen, "best_uci": best_uci, "loss": loss, "judgement": judgement,
            "is_capture": b.is_capture(m), "phase": phase, "clock_pct": 50.0, "motifs": []}


def seed_game(db, gid, rows, white="chesscom:A", black="chesscom:B", end_time=None):
    db.games.insert_one({
        "_id": gid, "rules": "chess", "time_class": "rapid",
        "end_time": end_time or dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2),
        "white": {"player_id": white}, "black": {"player_id": black},
        "analysis": {"opening": {"family": "Italian Game"}, "mined": {"white": False, "black": False}},
        "analysis_state": {"status": "done"}})
    db.game_moves.insert_one({"_id": gid, "version": 2, "moves": rows})


def run_job(db, gid, color, ev):
    class Ctx:
        evaluator = ev
    return mine.mine_game_job(db, {"payload": {"game_id": gid, "color": color}}, Ctx())


# --- motif detectors on hand-checked positions -----------------------------------

@pytest.mark.parametrize("fen,line,expected", [
    ("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7", "e8d7", "c7a8"], {"fork"}),          # Nc7+ royal fork
    ("4k3/8/2n5/8/8/8/8/3BK3 w - - 0 1", ["d1a4", "e8e7", "a4c6"], {"pin"}),           # Ba4 pins Nc6
    ("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], {"backRankMate", "mateIn1"}),
    ("6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", ["g5f7"], {"smotheredMate", "mateIn1"}),
    (PHILIDOR, PHILIDOR_LINE, {"smotheredMate", "mateIn2", "sacrifice"}),
    ("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", ["d1d5"], {"hangingPiece"}),
    ("8/8/8/q3k3/8/8/8/6KR w - - 0 1", ["h1h5", "e5d4", "h5a5"], {"skewer"}),          # Rh5+ skewers Qa5
    ("q3k3/8/8/8/4B3/8/8/4R1K1 w - - 0 1", ["e4a8"], {"discoveredAttack"}),            # Bxa8 discovered check
    ("8/P7/8/8/8/8/k7/4K3 w - - 0 1", ["a7a8q"], {"promotion", "pawnEndgame"}),
])
def test_motifs_detected(fen, line, expected):
    assert expected <= set(motifs.tag(chess.Board(fen), line))


@pytest.mark.parametrize("fen,line,absent", [
    ("rb2k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7"], "fork"),             # c7 is covered by the bishop
    ("4k3/1p6/2n5/8/8/8/8/3BK3 w - - 0 1", ["d1a4"], "pin"),             # pin but nothing comes of it
    ("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], "smotheredMate"),
    ("6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", ["g5f7"], "backRankMate"),     # checker isn't on the back rank
    ("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", ["d1d5"], "sacrifice"),
    ("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", ["d1d5"], "fork"),
])
def test_motifs_not_detected(fen, line, absent):
    assert absent not in motifs.tag(chess.Board(fen), line)


def test_hanging_piece_ignores_recaptures():
    fen = "4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1"
    assert "hangingPiece" not in motifs.tag(chess.Board(fen), ["d1d5"], prev_capture_square=chess.D5)


def test_endgame_tags():
    assert motifs.endgame_tags(chess.Board("8/5k2/8/8/8/8/R4K2/8 w - - 0 1")) == ["rookEndgame"]
    assert motifs.endgame_tags(chess.Board("8/5k2/8/3q4/8/8/Q4K2/8 w - - 0 1")) == ["queenEndgame"]
    assert motifs.endgame_tags(chess.Board("8/5k2/2n5/8/8/5N2/5K2/8 w - - 0 1")) == ["knightEndgame"]
    assert motifs.endgame_tags(chess.Board(START)) == []


# --- puzzle line logic -------------------------------------------------------------

def test_only_move_rules():
    b = chess.Board(PHILIDOR)
    W = chess.WHITE
    win = {"cp": 900, "mate": None, "pv": ["d5d8"]}
    assert puzzles.is_only_move(b, [win, {"cp": 0, "mate": None, "pv": ["g1f1"]}], W)
    assert not puzzles.is_only_move(b, [win, {"cp": 500, "mate": None, "pv": ["g1f1"]}], W)
    m1 = {"cp": MATE_CP - 1, "mate": 1, "pv": ["d5g8"]}
    assert puzzles.is_only_move(b, [m1, {"cp": 300, "mate": None, "pv": ["d5d8"]}], W)
    assert not puzzles.is_only_move(b, [m1, {"cp": MATE_CP - 1, "mate": 1, "pv": ["d5d8"]}], W)
    forced = chess.Board(PHILIDOR)
    forced.push_uci("d5g8")
    assert puzzles.is_only_move(forced, [{"cp": 0, "mate": None, "pv": ["d8g8"]}], chess.BLACK)


def test_find_line_mate():
    res = puzzles.find_line(chess.Board(PHILIDOR), FakeEvaluator(philidor_overrides()), 1000)
    assert res == {"line": PHILIDOR_LINE, "mate": True}


def test_find_line_drops_single_non_mate_move():
    # Qe4 is "the only move", but after the reply nothing is unique any more -> 1 move -> dropped
    ov = {epd(PHILIDOR): [{"cp": 900, "mate": None, "pv": ["d5e4"]}, {"cp": 0, "mate": None, "pv": ["g1f1"]}]}
    assert puzzles.find_line(chess.Board(PHILIDOR), FakeEvaluator(ov), 1000) is None


def test_find_line_needs_a_winning_eval():
    # the fake scores material only: +7 for White but no unique move -> no puzzle
    assert puzzles.find_line(chess.Board(PHILIDOR), FakeEvaluator(), 1000) is None


def test_accept_set():
    lines = [{"cp": 100, "mate": None, "pv": ["e2e4"]}, {"cp": 90, "mate": None, "pv": ["d2d4"]},
             {"cp": 80, "mate": None, "pv": ["g1h3"]}, {"cp": -200, "mate": None, "pv": ["f2f3"]}]
    assert puzzles.accept_set(lines, chess.WHITE, played_uci="g1h3") == ["e2e4", "d2d4"]
    # Black POV: White-POV cp +100 is bad for Black; best stays first
    assert puzzles.accept_set(lines, chess.BLACK)[0] == "e2e4"


# --- mine_game ---------------------------------------------------------------------

def test_mine_kinds_and_flags(db):
    rows = [row(1, START, "g1h3", "inaccuracy", 6.0, best_uci="e2e4"),
            row(2, PRE_PHILIDOR, "c8d8", "blunder", 60.0, best_uci="c8c1"),
            row(3, PHILIDOR, "g1f2", "blunder", 70.0, best_uci="d5g8")]
    seed_game(db, "chesscom:g1", rows, white="chesscom:A", black="chesscom:B")
    ev = FakeEvaluator(philidor_overrides())

    res = run_job(db, "chesscom:g1", "white", ev)
    assert res == {"mistakes": 2, "unique": 1}
    missed = db.mistakes.find_one({"_id": "chesscom:g1:3"})
    assert missed["kind"] == "missed_tactic" and missed["player_id"] == "chesscom:A"
    assert missed["exercise"]["mode"] == "unique" and missed["exercise"]["solution"] == PHILIDOR_LINE
    assert {"smotheredMate", "mateIn2", "sacrifice"} <= set(missed["motifs"])
    assert missed["opening_family"] == "Italian Game" and missed["time_class"] == "rapid"
    pos = db.mistakes.find_one({"_id": "chesscom:g1:1"})
    assert pos["kind"] == "positional" and pos["exercise"]["mode"] == "retry"
    assert pos["exercise"]["accept"] and "g1h3" not in pos["exercise"]["accept"]
    assert db.mistakes.find_one({"_id": "chesscom:g1:2"}) is None      # black's side untouched

    g = db.games.find_one({"_id": "chesscom:g1"})
    assert g["analysis"]["mined"] == {"white": True, "black": False}
    assert {j["key"] for j in db.jobs.find()} == {"stats:chesscom:A"}
    gm = db.game_moves.find_one({"_id": "chesscom:g1"})
    assert "smotheredMate" in gm["moves"][2]["motifs"] and gm["moves"][1]["motifs"] == []

    run_job(db, "chesscom:g1", "black", ev)
    allowed = db.mistakes.find_one({"_id": "chesscom:g1:2"})
    assert allowed["kind"] == "allowed_tactic" and allowed["player_id"] == "chesscom:B"
    assert allowed["exercise"]["mode"] == "retry" and "c8d8" not in allowed["exercise"]["accept"]
    assert "smotheredMate" in allowed["motifs"]
    assert db.games.find_one()["analysis"]["mined"] == {"white": True, "black": True}


def test_mine_is_idempotent(db):
    seed_game(db, "chesscom:g1", [row(3, PHILIDOR, "g1f2", best_uci="d5g8")])
    ev = FakeEvaluator(philidor_overrides())
    run_job(db, "chesscom:g1", "white", ev)
    created = db.mistakes.find_one()["created_at"]
    run_job(db, "chesscom:g1", "white", ev)
    assert db.mistakes.count_documents({}) == 1
    assert db.mistakes.find_one()["created_at"] == created


def test_mine_budget(db):
    rows = [row(2 * i + 1, START, "g1h3", "mistake", 10.0 + i, best_uci="e2e4") for i in range(14)]
    seed_game(db, "chesscom:g1", rows)
    ev = FakeEvaluator()
    run_job(db, "chesscom:g1", "white", ev)
    deep = list(db.mistakes.find({"deep": True}))
    shallow = list(db.mistakes.find({"deep": False}))
    assert len(deep) == mine.MAX_DEEP_PER_GAME and len(shallow) == 2
    assert {m["ply"] for m in shallow} == {1, 3}                 # the two smallest losses
    assert all(m["exercise"]["accept"] == ["e2e4"] for m in shallow)
    assert sum(1 for _, mpv in ev.calls if mpv == puzzles.ACCEPT_MULTIPV) == mine.MAX_DEEP_PER_GAME   # one accept search per deep mistake


def test_mine_requires_analysis(db):
    db.games.insert_one({"_id": "chesscom:x", "white": {"player_id": "chesscom:A"}})
    with pytest.raises(LookupError):
        run_job(db, "chesscom:x", "white", FakeEvaluator())


# --- optional smoke test against real Stockfish -------------------------------------

SF = os.getenv("STOCKFISH_PATH", "")
GAME_PGN = os.path.join(os.path.dirname(__file__), "..", "..", "game.pgn")


@pytest.mark.skipif(not (SF and os.path.exists(SF) and os.path.exists(GAME_PGN)),
                    reason="needs STOCKFISH_PATH and game.pgn")
def test_real_engine_smoke(db, capsys):
    from backend.analysis.engine import Evaluator
    from backend.analysis.game import analyse_game
    with open(GAME_PGN) as f:
        pgn = f.read()
    with Evaluator(path=SF) as ev:
        res = analyse_game(pgn, ev, nodes=60_000, refine=False)
    db.games.insert_one({"_id": "chesscom:smoke", "time_class": "rapid",
                         "end_time": dt.datetime(2025, 11, 20, tzinfo=dt.timezone.utc),
                         "white": {"player_id": "chesscom:W"}, "black": {"player_id": "chesscom:B"},
                         "analysis": res["summary"]})
    db.game_moves.insert_one({"_id": "chesscom:smoke", "moves": res["moves"]})
    with Evaluator(path=SF) as ev:          # mining runs as its own job, on a fresh engine
        for color in ("white", "black"):
            mine.mine_game(db, "chesscom:smoke", color, ev, nodes=int(os.getenv("SMOKE_NODES", 1_000_000)))
    docs = list(db.mistakes.find().sort("ply", 1))
    assert docs
    with capsys.disabled():
        print()
        for m in docs:
            ex = m["exercise"]
            print(f"  ply {m['ply']:>2} {m['color']:<5} {m['played_san']:<6} loss={m['loss']:5.1f} "
                  f"{m['kind']:<14} {ex['mode']:<6} sol={ex['solution']} accept={ex['accept']} "
                  f"motifs={m['motifs']}")
    for m in docs:
        ex = m["exercise"]
        if ex["mode"] == "unique":
            assert len(ex["solution"]) % 2 == 1
            b = chess.Board(ex["start_fen"])
            for u in ex["solution"]:
                b.push_uci(u)      # every move legal
        else:
            assert ex["accept"]


def test_inaccuracies_are_not_deep_mined(db):
    rows = [row(1, START, "g1h3", "inaccuracy", 6.0, best_uci="e2e4"),
            row(3, START, "g1h3", "mistake", 12.0, best_uci="e2e4")]
    seed_game(db, "chesscom:g1", rows)
    ev = FakeEvaluator()
    run_job(db, "chesscom:g1", "white", ev)
    by_ply = {m["ply"]: m for m in db.mistakes.find()}
    assert by_ply[3]["deep"] is True
    assert by_ply[1]["deep"] is False and by_ply[1]["exercise"]["accept"] == ["e2e4"]
    assert sum(1 for _, mpv in ev.calls if mpv == puzzles.ACCEPT_MULTIPV) == 1      # one pass-2 search, for the mistake only


def test_accept_search_uses_accept_nodes(db, monkeypatch):
    from backend import config
    monkeypatch.setattr(config, "PASS2_NODES", 1500)
    monkeypatch.setattr(config, "ACCEPT_NODES", 1000)
    seen = []

    class Rec(FakeEvaluator):
        def evaluate(self, board, nodes, multipv=1, **k):
            seen.append((multipv, nodes))
            return super().evaluate(board, nodes, multipv, **k)

    seed_game(db, "chesscom:g1", [row(3, START, "g1h3", "mistake", 12.0, best_uci="e2e4")])
    run_job(db, "chesscom:g1", "white", Rec())
    assert (puzzles.ACCEPT_MULTIPV, 1000) in seen
    assert all(n == 1500 for mpv, n in seen if mpv != puzzles.ACCEPT_MULTIPV)
