import io 
import time
import math
import chess
import requests
import chess.pgn
import chess.engine
import chess.polyglot 
from chess.engine import Cp


BOOK_PATH = "./openings/Book.bin" 

def game_phase(board: chess.Board, rating ,state) -> str:

    if state == "Endgame":
         return state
    pieces = sum(len(board.pieces(piece, chess.WHITE)) + len(board.pieces(piece, chess.BLACK))
                 for piece in [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT])
    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(board.pieces(chess.QUEEN, chess.BLACK))

    if board.fullmove_number <= 8 + (rating // 600) and pieces > 12:
         return "Opening"
    elif queens >= 1 and pieces > 6:
         return "Middlegame"
    else:
         return "Endgame"

def numeric_score(score):
    if score.is_mate():
        mate_in = score.mate()
        return 100000 if mate_in > 0 else -100000
    return score.score()

def calc_CPL(last_eval, current_eval):
    last_score = last_eval["score"].white()
    current_score = current_eval["score"].white()

    if last_score.is_mate() and current_score.is_mate():
        mate_last = abs(last_score.mate())
        mate_current = abs(current_score.mate())

        if mate_current < mate_last:
            return 0

        diff = mate_current - mate_last
        return diff * 1000

    if last_score.is_mate() != current_score.is_mate():
        return 50000

    return abs(numeric_score(current_score) - numeric_score(last_score))

def calc_accuracy(centipawn_loss, last_eval, current_eval):
    last_score = last_eval["score"].white()
    current_score = current_eval["score"].white()

    if last_score.is_mate() or current_score.is_mate():
        last_mate = last_score.mate()
        curr_mate = current_score.mate()

        if last_mate and curr_mate and abs(curr_mate) < abs(last_mate):
            return 100.0

        if last_mate and curr_mate and abs(curr_mate) == abs(last_mate):
            return 85.0

        if last_mate and (curr_mate is None or abs(curr_mate) > abs(last_mate)):
            return 30.0

        if not last_score.is_mate() and current_score.is_mate():
            return 100.0

    accuracy = 103.1668 * math.exp(-0.01 * centipawn_loss) - 3.1669
    return max(0, min(100, accuracy))

def mate_to_cp(score):
    mating, moves = None, None
    s = str(score)
    if s.startswith("#"):
        mating = s[1] == "+"  # True if white is mating
        moves = abs(int(s[2:])) if len(s) > 2 else 0
        value = 32000 - moves * 200
        if not mating:
            value = -value
        return value
    elif score.is_mate():
        return 0
    return None

def get_numeric_eval(eval_obj):
    s = eval_obj.white()
    if s.is_mate():
        return mate_to_cp(s)
    try:
        return s.score()
    except Exception:
        return 0

def calc_mate_accuracy(prev_best_info, post_info,is_white_move):
    played_score = post_info["score"].white() 
    prev_score = prev_best_info["score"].white()
    def parse_mate(s): 
        if s.startswith("#"): 
            side = s[1] == "+" 
            num = abs(int(s[2:])) if len(s) > 2 else 0 
            return side, num 
        return None, None
    

    mating, no_moves = parse_mate(str(played_score))
    mating_prev, no_moves_prev = parse_mate(str(prev_score))
    if (played_score.is_mate() and 
        prev_score.is_mate() and 
        mating_prev == mating and 
        is_white_move == mating):
        if no_moves < no_moves_prev: 
            return "Best", 100.0 
        else: 
            diff = int(no_moves) - int(no_moves_prev) 
            cpl = abs(diff * 10) 
            accuracy = 103.1668 * math.exp(-0.01 * cpl) - 3.1669 
            move_type = "Great" 
            if diff > 8: 
                move_type = "Inaccuracy" 
            elif diff > 3: 
                move_type = "Good" 
            return move_type, max(0, min(100, accuracy))

    prev_val = get_numeric_eval(prev_best_info["score"])
    curr_val = get_numeric_eval(post_info["score"])

    if prev_val is None or curr_val is None:
        return "Unknown", 50.0

    cpl = abs(prev_val - curr_val)

    accuracy = 103.1668 * math.exp(-0.04354 * (cpl / 100)) - 3.1669
    accuracy = max(0, min(100, accuracy))

    if cpl < 20:
        move_type = "Best"
    elif cpl < 100:
        move_type = "Great"
    elif cpl < 200:
        move_type = "Good"
    elif cpl < 400:
        move_type = "Inaccuracy"
    elif cpl < 1000:
        move_type = "Mistake"
    else:
        move_type = "Blunder"

    return move_type, accuracy

def classify_move(cpl, played_best, best_gap):
    if played_best and best_gap > 300:
        return "Brilliancy"
    if played_best:
        return "Best"
    elif cpl < 50:
        return "Great"
    elif cpl < 100:
        return "Good"
    elif cpl < 200:
        return "Inaccuracy"
    elif cpl < 400:
        return "Mistake"
    else:
        return "Blunder"




engine = chess.engine.SimpleEngine.popen_uci("/usr/games/stockfish")

with open ("./game.pgn", "r") as f:
    game = chess.pgn.read_game(f)

rating = (int(game.headers['WhiteElo']) + int(game.headers['BlackElo']))//2
board = game.board()


try:
    reader = chess.polyglot.open_reader(BOOK_PATH)
except FileNotFoundError:
    print(f"Error: Opening book not found at {BOOK_PATH}")
    print("Please download a .bin book and update the BOOK_PATH variable.")
    engine.quit()
    exit()

start_time = time.time()

state = "Opening"
prev_infos = engine.analyse(board, chess.engine.Limit(depth=15), multipv=2) 


in_book = True
white_acc_sum = 0
black_acc_sum = 0
white_moves = 0
black_moves = 0
left_book_by = None
white_postbook_moves = []
black_postbook_moves = []
move_count = {
    "Brilliancy": 0,
    "Book move": 0,
    "Best": 0,
    "Great": 0,
    "Good": 0,
    "Inaccuracy": 0,
    "Mistake": 0,
    "Blunder": 0,
}

for move in game.mainline_moves():
    forced_move = False
    move_san = board.san(move)
    is_white_move = board.turn

    prev_best_info = prev_infos[0]
    prev_best_score = prev_best_info["score"].white()

    if len(prev_infos) > 1:
        prev_second_score = prev_infos[1]["score"].white() 
    else:
        forced_move = True
        prev_second_score = prev_best_score 

    prev_best_pv = prev_best_info.get("pv", [])
    prev_best_move = prev_best_pv[0] if prev_best_pv else None

    best_gap = abs(numeric_score(prev_best_score) - numeric_score(prev_second_score))
    played_best = (prev_best_move == move)

    try:
        reader.find(board)
        current_in_book = True
    except IndexError:
        current_in_book = False

    board.push(move)

    try:
        reader.find(board)
        new_in_book = True
    except IndexError:
        new_in_book = False

    if in_book and not new_in_book:
        in_book = False
        left_book_by = "white" if is_white_move else "black"

    phase = game_phase(board, rating, state)
    state = phase

    post_infos = engine.analyse(board, chess.engine.Limit(depth=15), multipv=2)
    post_info = post_infos[0]
    post_score = post_info["score"].white()

    if in_book:
        centi_pawn_loss = 0
        accuracy = 100.0
        eval_str = "Book"
        move_class = "Book move"
    else:
        if post_score.is_mate() or prev_best_score.is_mate():
            move_class , accuracy =calc_mate_accuracy(prev_best_info,post_info,is_white_move)
            
            # add CPL for mate (Option B)
            centi_pawn_loss = calc_CPL(prev_best_info, post_info)

        else:
            centi_pawn_loss = calc_CPL(prev_best_info, post_info)
            accuracy = calc_accuracy(centi_pawn_loss, prev_best_info, post_info)
            move_class = classify_move(centi_pawn_loss, played_best, best_gap)

        eval_str = str(post_score)

    if not in_book and not forced_move:
        if is_white_move:
            white_acc_sum += accuracy
            white_moves += 1
        else:
            black_acc_sum += accuracy
            black_moves += 1

    if not in_book:
        if is_white_move and len(white_postbook_moves) < 5:
            white_postbook_moves.append(accuracy)
        elif not is_white_move and len(black_postbook_moves) < 5:
            black_postbook_moves.append( accuracy)

    move_count[move_class] += 1
    print(f"Move: {move_san:<7} | Eval: {eval_str:<10} | CPL: {centi_pawn_loss:<7.0f} | "
          f"Acc: {accuracy:<5.1f}% | {'Book move' if in_book else 'Out of book'} | {phase} | {move_class}")
    
    prev_infos = post_infos


end_time = time.time()

white_avg = white_acc_sum / white_moves if white_moves > 0 else 0
black_avg = black_acc_sum / black_moves if black_moves > 0 else 0

print(f"\nOverall Accuracy:")
print(f"White: {white_avg:.2f}%  ({white_moves} moves)")
print(f"Black: {black_avg:.2f}%  ({black_moves} moves)")
print(f"Total time taken: {end_time - start_time:.2f} seconds")

def summarize_postbook(player_moves, player_color):
    if not player_moves:
        print(f"{player_color}: No post-book moves tracked.")
        return
    avg_acc = sum(player_moves) / len(player_moves)
    print(f"{player_color} Accuracy: {avg_acc:.2f}%")

for move_type, count in move_count.items():
    print(f"{move_type}: {count}")
if left_book_by:
    print(f"Book left : {left_book_by}")
    print("Accuracy just after book:")
    summarize_postbook(white_postbook_moves, "White")
    summarize_postbook(black_postbook_moves, "Black")
else:
    print("\nNo book moves detected.")


reader.close()
engine.quit()
