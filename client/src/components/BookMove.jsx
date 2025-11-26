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
    <div className="flex gap-0 w-full">
      {/* Left Side - Book Move Stats */}
      <div className="bg-black border border-gray-700 flex-1">
        {/* Header */}
        <div className="p-4 border-b border-gray-700">
          <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Book Move Analysis</h3>
          <p className="text-xs text-gray-600 mt-1">Avg moves per game: {statsData.avg_book_moves_per_game.toFixed(2)}</p>
        </div>

        {/* User Stats */}
        <div className="p-4 border-b border-gray-700">
          <p className="text-xs text-gray-500 mb-3">When You Leave Book First</p>
          <div className="grid grid-cols-4 gap-2 mb-3">
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Win</p>
              <p className="text-sm font-medium text-green-400">{statsData.left_book_user.win}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Loss</p>
              <p className="text-sm font-medium text-red-400">{statsData.left_book_user.loss}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Draw</p>
              <p className="text-sm font-medium text-gray-400">{statsData.left_book_user.draw}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Total</p>
              <p className="text-sm font-medium text-gray-200">{userTotal}</p>
            </div>
          </div>
          <div className="flex justify-between items-center pt-2 border-t border-gray-700">
            <span className="text-xs text-gray-500">Win Rate</span>
            <span className="text-sm font-medium text-gray-200">{userWinRate}%</span>
          </div>
        </div>

        {/* Opponent Stats */}
        <div className="p-4">
          <p className="text-xs text-gray-500 mb-3">When Opponent Leaves Book First</p>
          <div className="grid grid-cols-4 gap-2 mb-3">
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Win</p>
              <p className="text-sm font-medium text-green-400">{statsData.left_book_opponent.win}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Loss</p>
              <p className="text-sm font-medium text-red-400">{statsData.left_book_opponent.loss}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Draw</p>
              <p className="text-sm font-medium text-gray-400">{statsData.left_book_opponent.draw}</p>
            </div>
            <div className="border border-gray-700 p-2 text-center">
              <p className="text-xs text-gray-600 mb-1">Total</p>
              <p className="text-sm font-medium text-gray-200">{oppTotal}</p>
            </div>
          </div>
          <div className="flex justify-between items-center pt-2 border-t border-gray-700">
            <span className="text-xs text-gray-500">Win Rate</span>
            <span className="text-sm font-medium text-gray-200">{oppWinRate}%</span>
          </div>
        </div>
      </div>

      {/* Right Side - Blunder Position */}
      <div className="bg-black border border-gray-700 border-l-0 w-80">
        {/* Header */}
        <div className="p-4 border-b border-gray-700">
          <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Blunder Position</h3>
          <p className="text-xs text-gray-600 mt-1">Position {currentBlunderIndex + 1} of {statsData.blunder_positions_concat.length}</p>
        </div>

        {/* Chess Board */}
        <div className="p-4">
          <div className="border border-gray-700 inline-block">
            {board.map((row, i) => (
              <div key={i} className="flex">
                {row.map((piece, j) => {
                  const isLight = (i + j) % 2 === 0;
                  return (
                    <div
                      key={`${i}-${j}`}
                      className={`w-8 h-8 flex items-center justify-center text-2xl ${
                        isLight ? 'bg-gray-700' : 'bg-gray-900'
                      }`}
                    >
                      {piece && (
                        <span className={piece === piece.toUpperCase() ? 'text-gray-100' : 'text-gray-400'}>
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

        {/* Buttons */}
        <div className="p-4 border-t border-gray-700 space-y-2">
          <button 
            className="w-full bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs font-medium py-2 px-4 border border-gray-700 transition-colors"
            onClick={() => window.open(`https://lichess.org/analysis/standard/${encodeURIComponent(statsData.blunder_positions_concat[currentBlunderIndex])}`, '_blank')}
          >
            Practice Position
          </button>
          <button 
            className="w-full bg-gray-800 hover:bg-gray-700 text-gray-400 text-xs py-2 px-4 border border-gray-700 transition-colors"
            onClick={nextBlunder}
          >
            Next Position
          </button>
        </div>
      </div>
    </div>
  );
}