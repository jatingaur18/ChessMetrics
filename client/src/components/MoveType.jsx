export default function ChessMoveTypeStats({ statsData }) {

  const moveTypeOrder = [
    "Best",
    "Great",
    "Good",
    "Book move",
    "Brilliancy",
    "Inaccuracy",
    "Mistake",
    "Blunder",
    "Missed Win"
  ];

  const moveTypeColors = {
    "Best": "bg-blue-900",
    "Great": "bg-green-900",
    "Good": "bg-teal-900",
    "Book move": "bg-purple-900",
    "Brilliancy": "bg-yellow-900",
    "Inaccuracy": "bg-orange-900",
    "Mistake": "bg-red-900",
    "Blunder": "bg-red-950",
    "Missed Win": "bg-pink-900"
  };

  const totalMoves = Object.values(statsData.movetype_percentages).reduce(
    (sum, item) => sum + item.count,
    0
  );

  const sortedData = moveTypeOrder.map(type => ({
    type,
    ...statsData.movetype_percentages[type]
  }));

  return (
    <div className="bg-black border border-gray-700">
      {/* Header */}
      <div className="p-4 border-b border-gray-700">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Move Quality Distribution</h3>
        <p className="text-xs text-gray-600 mt-1">Total Moves: {totalMoves.toLocaleString()}</p>
      </div>

      {/* Move Type List */}
      <div className="p-4">
        <div className="space-y-3">
          {sortedData.map((item) => (
            <div key={item.type}>
              <div className="flex justify-between items-center mb-1.5">
                <div className="flex items-center gap-2">
                  <div className={`w-2 h-2 ${moveTypeColors[item.type]} border border-gray-700`}></div>
                  <span className="text-xs text-gray-400">{item.type}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-gray-500">{item.count}</span>
                  <span className="text-xs font-medium text-gray-200 w-12 text-right">
                    {item.pct.toFixed(1)}%
                  </span>
                </div>
              </div>
              <div className="w-full bg-gray-800 h-1.5 border border-gray-700">
                <div 
                  className={`${moveTypeColors[item.type]} h-full`}
                  style={{ width: `${item.pct}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Summary Stats */}
      <div className="p-4 border-t border-gray-700">
        <div className="grid grid-cols-2 gap-3">
          <div className="border border-gray-700 p-2">
            <p className="text-xs text-gray-500 mb-1">Positive Moves</p>
            <p className="text-sm font-medium text-green-400">
              {(
                statsData.movetype_percentages["Best"].pct +
                statsData.movetype_percentages["Great"].pct +
                statsData.movetype_percentages["Good"].pct +
                statsData.movetype_percentages["Brilliancy"].pct
              ).toFixed(1)}%
            </p>
          </div>
          <div className="border border-gray-700 p-2">
            <p className="text-xs text-gray-500 mb-1">Errors</p>
            <p className="text-sm font-medium text-red-400">
              {(
                statsData.movetype_percentages["Inaccuracy"].pct +
                statsData.movetype_percentages["Mistake"].pct +
                statsData.movetype_percentages["Blunder"].pct +
                statsData.movetype_percentages["Missed Win"].pct
              ).toFixed(1)}%
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}