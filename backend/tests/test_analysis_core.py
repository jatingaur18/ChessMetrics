import io
import os

import chess
import chess.pgn
import pytest

from backend.analysis import clocks, divider, endgame, labels, openings
from backend.analysis.game import SkipGame, analyse_game, parse
from backend.analysis.winpct import MATE_CP, game_accuracy, move_accuracy, win_pct
from backend.tests.fakes import SCHOLARS_MATE, FakeEvaluator

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


# --- win% / accuracy (Lichess formulas) ---

def test_win_pct_matches_lichess_curve():
    assert win_pct(0) == pytest.approx(50.0)
    assert win_pct(300) == pytest.approx(75.11, abs=0.01)
    assert win_pct(5000) == win_pct(1000)          # clamped at ±1000
    assert win_pct(MATE_CP - 3) == win_pct(1000)


def test_move_accuracy_is_asymmetric_and_bounded():
    assert move_accuracy(50, 60) == 100.0           # improving never costs
    assert move_accuracy(60, 50) == pytest.approx(64.58, abs=0.01)  # 10-point drop (+1 lila bonus)
    assert move_accuracy(100, 0) == 0.0


def test_one_blunder_hurts_game_accuracy():
    clean = [20, 25, 20, 30, 25, 30, 20, 25, 30, 20]
    blunder = clean[:5] + [600, 580, 600, 590, 600]   # eval jumps for White right after Black's ply 6
    w_clean, _ = game_accuracy(clean)
    w_bl, b_bl = game_accuracy(blunder)
    assert w_clean > 95
    assert b_bl < w_clean - 15          # Black, who blundered, is punished
    assert w_bl > 95


# --- phases ---

def test_divider_start_is_opening_and_bare_kings_end():
    boards = [chess.Board()]
    middle, end = divider.divide(boards)
    assert middle is None and end is None
    eg = chess.Board("8/5k2/8/8/8/8/2K5/8 w - - 0 1")
    assert divider.majors_and_minors(eg) == 0


def test_divider_on_sample_game():
    with open(os.path.join(ROOT, "game.pgn")) as f:
        game = chess.pgn.read_game(f)
    b = game.board()
    boards = [b.copy()]
    for m in game.mainline_moves():
        b.push(m)
        boards.append(b.copy())
    middle, end = divider.divide(boards)
    assert middle is not None and end is not None and 10 < middle < end
    assert divider.phase_of(1, middle, end) == "opening"
    assert divider.phase_of(end, middle, end) == "endgame"


# --- openings ---

def _boards(moves_san):
    b = chess.Board()
    out = [b.copy()]
    for san in moves_san.split():
        b.push_san(san)
        out.append(b.copy())
    return out


def test_opening_by_position_handles_transposition():
    a = openings.classify(_boards("d4 Nf6 c4 e6 Nc3 Bb4"))
    b = openings.classify(_boards("c4 e6 Nc3 Nf6 d4 Bb4"))
    assert a["name"] == b["name"]
    assert a["family"] == "Nimzo-Indian Defense"


def test_split_name():
    assert openings.split_name("Sicilian Defense: Najdorf Variation, English Attack") == \
        ("Sicilian Defense", "Najdorf Variation", "English Attack")
    assert openings.split_name("Italian Game") == ("Italian Game", None, None)


def test_header_fallback_strips_moves():
    o = openings.from_headers({"ECO": "C42", "ECOUrl": "https://www.chess.com/openings/Petrovs-Defense-3.d3-Nc6"})
    assert o["name"] == "Petrovs Defense"


# --- labels ---

def E(cp, mate=None):
    return {"cp": cp, "mate": mate, "pv": []}


def test_judgement_thresholds_are_mover_pov():
    assert labels.judgement(E(0), E(0), True, 4.9) is None
    assert labels.judgement(E(0), E(-400), True, 20) == "blunder"
    # Black to move: eval going up for White is a loss for Black
    assert labels.judgement(E(0), E(400), False, 20) == "blunder"


def test_chesscom_v2_cutoffs():
    # expected points lost: 0.05 / 0.10 / 0.20
    assert labels.judgement(E(0), E(0), True, 5) == "inaccuracy"
    assert labels.judgement(E(0), E(0), True, 15) == "mistake"
    assert labels.judgement(E(0), E(0), True, 19.9) == "mistake"
    assert labels.judgement(E(0), E(0), True, 20) == "blunder"
    # +9 -> +6 is only an inaccuracy on the expected-score scale (0.965 -> 0.901)
    from backend.analysis.winpct import pov_win
    loss = pov_win(900, True) - pov_win(600, True)
    assert labels.judgement(E(900), E(600), True, loss) == "inaccuracy"


def test_miss_rule():
    opp_blunder = {"loss": 25.0}
    # opponent blundered, we could be winning (85) but drop to roughly equal (55): miss
    assert labels.is_miss("mistake", 85, 55, opp_blunder)
    # same, but we end up clearly lost: stays a blunder
    assert not labels.is_miss("blunder", 85, 30, opp_blunder)
    assert labels.is_miss("blunder", 85, 45, opp_blunder)
    # still clearly winning after the move: just an inaccuracy
    assert not labels.is_miss("inaccuracy", 95, 88, opp_blunder)
    # opponent's previous move was fine: no miss
    assert not labels.is_miss("mistake", 85, 55, {"loss": 3.0})


def test_critical_candidate_gate():
    ok = dict(win_second=60, win_after=70, in_check=False, promotion=False)
    assert labels.critical_candidate(**ok)
    assert not labels.critical_candidate(**{**ok, "win_second": 95})   # already winning anyway
    assert not labels.critical_candidate(**{**ok, "win_after": 40})    # worse than equal after
    assert not labels.critical_candidate(**{**ok, "in_check": True})


def test_mate_rules():
    # walked into mate from equality -> blunder; from already lost -> inaccuracy
    assert labels.judgement(E(0), E(-MATE_CP + 3, -3), True, 50) == "blunder"
    assert labels.judgement(E(-1200), E(-MATE_CP + 3, -3), True, 3) == "inaccuracy"
    # had mate, still +12 -> inaccuracy; mate delayed -> nothing
    assert labels.judgement(E(MATE_CP - 2, 2), E(1200), True, 0) == "inaccuracy"
    assert labels.judgement(E(MATE_CP - 2, 2), E(MATE_CP - 5, 5), True, 0) is None


def test_sacrifice_detection():
    # Bxh7+ style: bishop takes pawn, can be taken by king -> sacrifice
    b = chess.Board("r1bq1rk1/pppn1ppp/4p3/3pP3/1b1P4/2NB1N2/PPP2PPP/R2QK2R w KQ - 0 1")
    assert labels.sacrificed_piece(b, chess.Move.from_uci("d3h7")) == "h7"
    # Ordinary developing move: nothing hangs
    assert labels.sacrificed_piece(chess.Board(), chess.Move.from_uci("g1f3")) is None
    # Knight on e3 already forks Qd1/Rf1: saving the queen "leaves" a rook that was hanging anyway
    b = chess.Board("r2q1rk1/5ppp/p1bNp3/1pp1P3/5P2/1P1Pn3/PBP3PP/R2Q1RK1 w - - 2 16")
    assert labels.sacrificed_piece(b, chess.Move.from_uci("d1e2")) is None


# --- endgames, clocks ---

def test_endgame_types():
    assert endgame.endgame_type(chess.Board("8/5k2/3r4/8/8/3R4/2K5/8 w - - 0 1")) == "rook"
    assert endgame.endgame_type(chess.Board("8/5kp1/8/8/8/8/2K3P1/8 w - - 0 1")) == "pawn"
    assert endgame.endgame_type(chess.Board("8/5k2/3b4/8/8/3B4/2K5/8 w - - 0 1")) == "opposite-colored bishops"
    assert endgame.signature(chess.Board("8/5kp1/8/8/8/8/2K2RP1/8 w - - 0 1")) == "KRPvKP"


def test_clock_fields():
    rows = clocks.clock_fields([598, 597, 590, 580], 600, 0)
    assert rows[0]["move_time"] == 2 and rows[2]["move_time"] == 8
    assert clocks.parse_time_control("180+2") == (180, 2)
    assert clocks.parse_time_control("1/86400") == (None, None)


# --- whole game ---

def test_analyse_game_shapes_and_attribution():
    after_nf6 = chess.Board()
    for san in "e4 e5 Bc4 Nc6 Qh5 Nf6".split():
        after_nf6.push_san(san)
    ev = FakeEvaluator({after_nf6.epd(): [{"cp": MATE_CP - 1, "mate": 1, "pv": ["h5f7"]}]})
    out = analyse_game(SCHOLARS_MATE, ev, nodes=1000)
    moves, s = out["moves"], out["summary"]
    assert [m["color"] for m in moves] == ["white", "black"] * 3 + ["white"]
    assert moves[-1]["san"] == "Qxf7#"
    assert moves[5]["san"] == "Nf6" and moves[5]["judgement"] == "blunder"   # allowed mate
    assert moves[1]["is_book"] and moves[0]["label"] == "book"
    assert moves[2]["clock_left"] == 590 and moves[2]["move_time"] == 8
    assert s["accuracy"]["white"] > s["accuracy"]["black"]
    assert s["opening"]["family"]
    assert s["counts"]["black"]["blunder"] >= 1


def test_each_position_evaluated_once():
    ev = FakeEvaluator()
    analyse_game(SCHOLARS_MATE, ev, nodes=1000, refine=False)
    assert len([c for c in ev.calls if c[1] == 1]) == 8   # 7 plies + start


def test_skip_variants_and_empty():
    with pytest.raises(SkipGame):
        parse('[Variant "Chess960"]\n[FEN "x"]\n\n1. e4 *')
    with pytest.raises(SkipGame):
        parse('[Event "x"]\n\n*')
