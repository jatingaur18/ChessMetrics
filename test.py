import io
import time
import math
import chess
import requests
import chess.pgn
import chess.engine
from chess.engine import Cp
import chess.polyglot 


BOOK_PATH = "/home/jatin/projects/ChessMetrics/openings/baron30.bin" 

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
        else:
            if current_score.is_mate():
                return 100.0
            elif last_score.is_mate() and not current_score.is_mate():
                return 0.0

    accuracy = 103.1668 * math.exp(-0.04354 * centipawn_loss) - 3.1669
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
print(game_data['games'][1]['pgn'])
game_data = game_data['games'][0]['pgn']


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


in_opening = True


for move in game.mainline_moves():
    
    move_san = board.san(move) 
    
    is_book_move = False
    if in_opening:
        try:
            book_moves_for_position = [entry.move for entry in reader.find_all(board)]
            if not book_moves_for_position:
                in_opening = False
            elif move in book_moves_for_position:
                is_book_move = True
            else:
                in_opening = False
        except IndexError:
            in_opening = False
    
    board.push(move)
    
    phase = game_phase(board,rating,state)
    state = phase
    info = engine.analyse(board, chess.engine.Limit(depth=15))

    if is_book_move:
        centi_pawn_loss = 0
        accuracy = 100.0
        eval_str = "Book"
    else:
        centi_pawn_loss = calc_CPL(last_eval, info)
        accuracy = calc_accuracy(centi_pawn_loss, last_eval, info)
        eval_str = str(info['score'].white())


    print(f"Move: {move_san:<7} | Eval: {eval_str:<10} | CPL: {centi_pawn_loss:<7.0f} | Acc: {accuracy:<5.1f}% | Book: {is_book_move}")
    
    last_eval = info

end_time = time.time()

print(f"\nTotal time taken: {end_time - start_time:.2f} seconds")

reader.close()
engine.quit()