export default function RecentGamesComponent() {
  const gamesData = [
    {
      url: "https://www.chess.com/game/live/144204111518",
      date: "2025.10.12",
      opponent: "jinjo_j",
      opponentRating: 1627,
      userColor: "black",
      result: "loss",
      termination: "resigned",
      userAccuracy: 48.26,
      opponentAccuracy: 90.44,
      opening: "Italian Game",
      timeControl: "10 min"
    },
    {
      url: "https://www.chess.com/game/live/144203578946",
      date: "2025.10.12",
      opponent: "antoine1548",
      opponentRating: 1673,
      userColor: "black",
      result: "loss",
      termination: "checkmated",
      userAccuracy: 67.13,
      opponentAccuracy: 76.22,
      opening: "Queens Gambit Declined",
      timeControl: "10 min"
    },
    {
      url: "https://www.chess.com/game/live/144203259584",
      date: "2025.10.12",
      opponent: "arbab650",
      opponentRating: 1632,
      userColor: "black",
      result: "win",
      termination: "checkmate",
      userAccuracy: 67.56,
      opponentAccuracy: 53.02,
      opening: "Bishops Opening",
      timeControl: "10 min"
    },
    {
      url: "https://www.chess.com/game/live/144089322334",
      date: "2025.10.09",
      opponent: "jassiwins",
      opponentRating: 1645,
      userColor: "white",
      result: "loss",
      termination: "checkmated",
      userAccuracy: 55.66,
      opponentAccuracy: 64.36,
      opening: "Queens Pawn Opening",
      timeControl: "10 min"
    },
    {
      url: "https://www.chess.com/game/live/144089231346",
      date: "2025.10.09",
      opponent: "Unclebreakfast",
      opponentRating: 1624,
      userColor: "black",
      result: "win",
      termination: "resignation",
      userAccuracy: 75.01,
      opponentAccuracy: 66.18,
      opening: "Queens Pawn Opening",
      timeControl: "10 min"
    }
  ];

  const getResultColor = (result) => {
    if (result === "win") return "text-green-400";
    if (result === "loss") return "text-red-400";
    return "text-gray-400";
  };

  const getResultBg = (result) => {
    if (result === "win") return "bg-green-900";
    if (result === "loss") return "bg-red-900";
    return "bg-gray-700";
  };

  const formatDate = (dateStr) => {
    const [year, month, day] = dateStr.split('.');
    return `${month}/${day}`;
  };

  return (
    <div className="bg-black border border-gray-700 w-full">
      {/* Header */}
      <div className="p-3 border-b border-gray-700">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Recent Games</h3>
      </div>

      {/* Games List */}
      <div className="divide-y divide-gray-700">
        {gamesData.map((game, index) => (
          <div key={index} className="p-3 hover:bg-gray-900 transition-colors">
            {/* Main Row */}
            <div className="flex justify-between items-center mb-2">
              <div className="flex items-center gap-2.5 flex-1 min-w-0">
                <div className={`w-3 h-3 flex-shrink-0 border border-gray-700 ${game.userColor === 'white' ? 'bg-gray-200' : 'bg-gray-800'}`}></div>
                <span className="text-sm text-gray-200 font-medium truncate">vs {game.opponent}</span>
                <span className="text-sm text-gray-500">({game.opponentRating})</span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="text-sm text-gray-500">{formatDate(game.date)}</span>
                <div className={`px-2 py-0.5 ${getResultBg(game.result)} border border-gray-700 text-xs font-semibold ${getResultColor(game.result)} uppercase`}>
                  {game.result === 'win' ? 'W' : game.result === 'loss' ? 'L' : 'D'}
                </div>
              </div>
            </div>

            {/* Accuracy Row */}
            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2 flex-1">
                <span className="text-xs text-gray-500">Accuracy</span>
                <div className="flex-1 bg-gray-800 h-2 border border-gray-700">
                  <div 
                    className="bg-gray-500 h-full"
                    style={{ width: `${game.userAccuracy}%` }}
                  />
                </div>
                <span className="text-sm text-gray-300 font-medium w-10 text-right">{game.userAccuracy.toFixed(0)}%</span>
              </div>
              <a 
                href={game.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-gray-400 hover:text-gray-300 transition-colors text-sm"
              >
                →
              </a>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}