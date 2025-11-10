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
    if board.fullmove_number <= 10 + (rating // 600) or pieces > 12:
         return "Opening"
    elif queens >= 1 and pieces > 6:
         return "Middlegame"
    else:
         return "Endgame"

def calc_CPL(last_eval, current_eval):

    current_score = current_eval["score"].white()
    last_score = last_eval["score"].white()

    def numeric_score(score):
        if score.is_mate():
            mate_in = score.mate()
            return 100000 - abs(mate_in) * 1000 if mate_in > 0 else -100000 + abs(mate_in) * 1000
        return score.score()

    return abs(numeric_score(current_score) - numeric_score(last_score))


def calc_accuracy(centipawn_loss, last_eval, current_eval):
    last_score = last_eval["score"].white()
    current_score = current_eval["score"].white()

    if last_score.is_mate() or current_score.is_mate():
        if last_score.is_mate() and current_score.is_mate():
            if abs(current_score.mate()) < abs(last_score.mate()):
                return 100.0
            else:
                return 80.0
        elif current_score.is_mate():
            return 100.0
        elif last_score.is_mate() and not current_score.is_mate():
            return 0.0

    accuracy = 103.1668 * math.exp(-0.01 * centipawn_loss) - 3.1669
    return max(0, min(100, accuracy))

def fetch_data(url):
    header = {
        "User-Agent" : "chessapp"
    }
    res = requests.get(url, headers=header)
    return res.json()


user = "jughead_iv"
url = f"https://api.chess.com/pub/player/{user}/games/archives"
res = fetch_data(url)
url = res['archives'][-1]
game_data = fetch_data(url)
game_data = game_data['games'][1]['pgn']
print(game_data)


engine = chess.engine.SimpleEngine.popen_uci("/usr/games/stockfish")


pgn = io.StringIO(game_data)
game = chess.pgn.read_game(pgn)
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
last_eval = engine.analyse(board, chess.engine.Limit(depth=15)) 


in_book = True
white_acc_sum = 0
black_acc_sum = 0
white_moves = 0
black_moves = 0

for move in game.mainline_moves():
    move_san = board.san(move) 
    is_white_move = board.turn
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

    phase = game_phase(board, rating, state)
    state = phase
    info = engine.analyse(board, chess.engine.Limit(depth=15))

    if in_book:
        centi_pawn_loss = 0
        accuracy = 100.0
        eval_str = "Book"
    else:
        centi_pawn_loss = calc_CPL(last_eval, info)
        accuracy = calc_accuracy(centi_pawn_loss, last_eval, info)
        eval_str = str(info['score'].white())

    if not in_book:
        if is_white_move:
            white_acc_sum += accuracy
            white_moves += 1
        else:
            black_acc_sum += accuracy
            black_moves += 1

    print(f"Move: {move_san:<7} | Eval: {eval_str:<10} | CPL: {centi_pawn_loss:<7.0f} | Acc: {accuracy:<5.1f}% | Book: {'Book move' if in_book else 'Out of book'} | Phase: {phase}")
    
    last_eval = info

end_time = time.time()

white_avg = white_acc_sum / white_moves if white_moves > 0 else 0
black_avg = black_acc_sum / black_moves if black_moves > 0 else 0

print(f"\nOverall Accuracy:")
print(f"White: {white_avg:.2f}%  ({white_moves} moves)")
print(f"Black: {black_avg:.2f}%  ({black_moves} moves)")
print(f"Total time taken: {end_time - start_time:.2f} seconds")

reader.close()
engine.quit()