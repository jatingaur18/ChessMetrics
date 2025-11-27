export default function RecentGamesComponent({ gamesData = [] }) {
  const USERNAME = "jughead_IV";



  let games = [];
  if (Array.isArray(gamesData)) {
    games = gamesData;
  } else if (gamesData && typeof gamesData === 'object') {

    games = gamesData.games || gamesData.data || gamesData.recent_games || [];
  }


  const parseGameData = (game) => {
    try {

      const userColor = game.white.username.toLowerCase() === USERNAME.toLowerCase() ? 'white' : 'black';
      const isWhite = userColor === 'white';


      const opponent = isWhite ? game.black.username : game.white.username;
      const opponentRating = isWhite ? game.black.rating : game.white.rating;


      const userResult = isWhite ? game.white.result : game.black.result;
      let result;
      if (userResult === 'win') {
        result = 'win';
      } else if (userResult === 'resigned' || userResult === 'checkmated' || userResult === 'timeout' || userResult === 'abandoned') {
        result = 'loss';
      } else {
        result = 'draw';
      }


      const userAccuracy = isWhite ? game.analysis?.overall_accuracy?.white : game.analysis?.overall_accuracy?.black;
      const opponentAccuracy = isWhite ? game.analysis?.overall_accuracy?.black : game.analysis?.overall_accuracy?.white;


      let opening = 'Unknown Opening';
      const ecoMatch = game.pgn?.match(/\[ECO "([^"]+)"\]/);
      if (ecoMatch) {
        opening = ecoMatch[1];
      }


      let date = '';
      const dateMatch = game.pgn?.match(/\[Date "([^"]+)"\]/);
      if (dateMatch) {
        date = dateMatch[1];
      }


      const timeControl = `${Math.floor(game.time_control / 60)} min`;

      return {
        url: game.url,
        date,
        opponent,
        opponentRating,
        userColor,
        result,
        userAccuracy: userAccuracy || 0,
        opponentAccuracy: opponentAccuracy || 0,
        opening,
        timeControl
      };
    } catch (error) {
      console.error('Error parsing game data:', error, game);
      return null;
    }
  };

  const getResultColor = (result) => {
    if (result === "win") return "text-[#4caf50]";
    if (result === "loss") return "text-[#d32f2f]";
    return "text-[#9ca3af]";
  };

  const getResultBg = (result) => {
    if (result === "win") return "bg-[#4caf50]";
    if (result === "loss") return "bg-[#d32f2f]";
    return "bg-[#505050]";
  };

  const formatDate = (dateStr) => {
    const [year, month, day] = dateStr.split('.');
    return `${month}/${day}`;
  };


  const parsedGames = games.map(parseGameData).filter(game => game !== null);

  return (
    <div className="bg-[#121110] border border-[#252525] w-full">
      <div className="p-3 border-b border-[#252525]">
        <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Recent Games</h3>
      </div>

      <div className="divide-y divide-[#252525]">
        {parsedGames.length === 0 ? (
          <div className="p-4 text-center text-[#555555] text-sm">No recent games</div>
        ) : (
          parsedGames.map((game, index) => (
            <div key={index} className="p-3 hover:bg-[#1a1918] transition-colors">
              <div className="flex justify-between items-center mb-2">
                <div className="flex items-center gap-2.5 flex-1 min-w-0">
                  <div className={`w-3 h-3 flex-shrink-0 border border-[#252525] ${game.userColor === 'white' ? 'bg-white' : 'bg-[#1a1a1a]'}`}></div>
                  <span className="text-sm text-white font-semibold truncate">vs {game.opponent}</span>
                  <span className="text-sm text-[#555555]">({game.opponentRating})</span>
                </div>
                <div className="flex items-center gap-2.5">
                  <span className="text-sm text-[#555555]">{formatDate(game.date)}</span>
                  <div className={`px-2 py-0.5 ${getResultBg(game.result)} border border-[#252525] text-xs font-bold ${getResultColor(game.result)} uppercase`}>
                    {game.result === 'win' ? 'W' : game.result === 'loss' ? 'L' : 'D'}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2 flex-1">
                  <span className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Accuracy</span>
                  <div className="flex-1 bg-[#202020] h-2 rounded-full border border-[#252525]">
                    <div
                      className="bg-[#9ca3af] h-full rounded-full"
                      style={{ width: `${game.userAccuracy}%` }}
                    />
                  </div>
                  <span className="text-sm text-white font-bold w-10 text-right">{game.userAccuracy.toFixed(0)}%</span>
                </div>
                <a
                  href={game.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[#9ca3af] hover:text-white transition-colors text-sm"
                >
                  →
                </a>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}