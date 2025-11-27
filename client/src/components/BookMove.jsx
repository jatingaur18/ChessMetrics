import { useState } from 'react';

export default function BookStatsAndBlunderPosition({ statsData }) {


  const [currentBlunderIndex, setCurrentBlunderIndex] = useState(0);

  const parseFEN = (fen) => {
    const [position] = fen.split(' ');
    const rows = position.split('/');
    const board = [];

    rows.forEach(row => {
      const boardRow = [];
      for (let char of row) {
        if (isNaN(char)) {
          boardRow.push(char);
        } else {
          for (let i = 0; i < parseInt(char); i++) {
            boardRow.push('');
          }
        }
      }
      board.push(boardRow);
    });

    return board;
  };

  const getPieceSymbol = (piece) => {
    const symbols = {
      'K': '♔', 'Q': '♕', 'R': '♖', 'B': '♗', 'N': '♘', 'P': '♙',
      'k': '♚', 'q': '♛', 'r': '♜', 'b': '♝', 'n': '♞', 'p': '♟'
    };
    return symbols[piece] || '';
  };

  const board = parseFEN(statsData.blunder_positions_concat[currentBlunderIndex]);

  const userTotal = statsData.left_book_user.win + statsData.left_book_user.loss +
    statsData.left_book_user.draw + statsData.left_book_user.unknown;
  const userWinRate = ((statsData.left_book_user.win / userTotal) * 100).toFixed(1);

  const oppTotal = statsData.left_book_opponent.win + statsData.left_book_opponent.loss +
    statsData.left_book_opponent.draw + statsData.left_book_opponent.unknown;
  const oppWinRate = ((statsData.left_book_opponent.win / oppTotal) * 100).toFixed(1);

  const nextBlunder = () => {
    setCurrentBlunderIndex((prev) => (prev + 1) % statsData.blunder_positions_concat.length);
  };

  return (
    <div className="flex flex-col lg:flex-row gap-0 w-full">
      <div className="bg-[#121110] border border-[#252525] flex-1">
        <div className="p-4 border-b border-[#252525]">
          <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Book Move Analysis</h3>
          <p className="text-[0.65rem] text-[#555555] mt-1 uppercase tracking-wide">Avg moves per game: {statsData.avg_book_moves_per_game.toFixed(2)}</p>
        </div>

        <div className="p-4 border-b border-[#252525]">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">When You Leave Book First</p>
          <div className="grid grid-cols-4 gap-2 mb-3">
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Win</p>
              <p className="text-sm font-bold text-[#4caf50]">{statsData.left_book_user.win}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Loss</p>
              <p className="text-sm font-bold text-[#d32f2f]">{statsData.left_book_user.loss}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Draw</p>
              <p className="text-sm font-bold text-[#9ca3af]">{statsData.left_book_user.draw}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Total</p>
              <p className="text-sm font-bold text-white">{userTotal}</p>
            </div>
          </div>
          <div className="flex justify-between items-center pt-2 border-t border-[#252525]">
            <span className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Win Rate</span>
            <span className="text-sm font-bold text-white">{userWinRate}%</span>
          </div>
        </div>

        <div className="p-4">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">When Opponent Leaves Book First</p>
          <div className="grid grid-cols-4 gap-2 mb-3">
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Win</p>
              <p className="text-sm font-bold text-[#4caf50]">{statsData.left_book_opponent.win}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Loss</p>
              <p className="text-sm font-bold text-[#d32f2f]">{statsData.left_book_opponent.loss}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Draw</p>
              <p className="text-sm font-bold text-[#9ca3af]">{statsData.left_book_opponent.draw}</p>
            </div>
            <div className="border border-[#252525] p-2 text-center bg-[#0a0a09]">
              <p className="text-[0.65rem] text-[#555555] mb-1 uppercase tracking-wide">Total</p>
              <p className="text-sm font-bold text-white">{oppTotal}</p>
            </div>
          </div>
          <div className="flex justify-between items-center pt-2 border-t border-[#252525]">
            <span className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Win Rate</span>
            <span className="text-sm font-bold text-white">{oppWinRate}%</span>
          </div>
        </div>
      </div>

      <div className="bg-[#121110] border border-[#252525] lg:border-l-0 w-full lg:w-80">
        <div className="p-4 border-b border-[#252525]">
          <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Blunder Position</h3>
          <p className="text-[0.65rem] text-[#555555] mt-1 uppercase tracking-wide">Position {currentBlunderIndex + 1} of {statsData.blunder_positions_concat.length}</p>
        </div>

        <div className="p-4">
          <div className="border border-[#252525] inline-block">
            {board.map((row, i) => (
              <div key={i} className="flex">
                {row.map((piece, j) => {
                  const isLight = (i + j) % 2 === 0;
                  return (
                    <div
                      key={`${i}-${j}`}
                      className={`w-8 h-8 flex items-center justify-center text-2xl ${isLight ? 'bg-[#3d3d3d]' : 'bg-[#1a1a1a]'
                        }`}
                    >
                      {piece && (
                        <span className={piece === piece.toUpperCase() ? 'text-white' : 'text-[#9ca3af]'}>
                          {getPieceSymbol(piece)}
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>

        <div className="p-4 border-t border-[#252525] space-y-2">
          <button
            className="w-full bg-[#202020] hover:bg-[#333333] text-white text-xs font-semibold py-2 px-4 border border-[#252525] transition-colors uppercase tracking-wide"
            onClick={() => window.open(`https://lichess.org/analysis/standard/${encodeURIComponent(statsData.blunder_positions_concat[currentBlunderIndex])}`, '_blank')}
          >
            Practice Position
          </button>
          <button
            className="w-full bg-[#121110] hover:bg-[#1a1918] text-[#9ca3af] text-xs py-2 px-4 border border-[#252525] transition-colors uppercase tracking-wide"
            onClick={nextBlunder}
          >
            Next Position
          </button>
        </div>
      </div>
    </div>
  );
}