from analysis import analyze_game
import chess.engine

engine = chess.engine.SimpleEngine.popen_uci("/usr/games/stockfish")

with open("game.pgn",'r') as f:
    pgn = f.read()

result = analyze_game(engine, pgn)

engine.quit()
# print(result)
