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
    "Best": "bg-[#3b82f6]",
    "Great": "bg-[#4caf50]",
    "Good": "bg-[#81c784]",
    "Book move": "bg-[#7c3aed]",
    "Brilliancy": "bg-[#f59e0b]",
    "Inaccuracy": "bg-[#fb923c]",
    "Mistake": "bg-[#ef4444]",
    "Blunder": "bg-[#991b1b]",
    "Missed Win": "bg-[#ec4899]"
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
    <div className="bg-[#121110] border border-[#252525]">
      {/* Header */}
      <div className="p-4 border-b border-[#252525]">
        <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Move Quality Distribution</h3>
        <p className="text-[0.65rem] text-[#555555] mt-1 uppercase tracking-wide">Total Moves: {totalMoves.toLocaleString()}</p>
      </div>

      {/* Move Type List */}
      <div className="p-4">
        <div className="space-y-3">
          {sortedData.map((item) => (
            <div key={item.type}>
              <div className="flex justify-between items-center mb-1.5">
                <div className="flex items-center gap-2">
                  <div className={`w-2 h-2 ${moveTypeColors[item.type]} border border-[#252525]`}></div>
                  <span className="text-xs text-[#9ca3af] font-medium">{item.type}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-[#555555]">{item.count}</span>
                  <span className="text-xs font-bold text-white w-12 text-right">
                    {item.pct.toFixed(1)}%
                  </span>
                </div>
              </div>
              <div className="w-full bg-[#202020] h-1.5 rounded-full border border-[#252525]">
                <div
                  className={`${moveTypeColors[item.type]} h-full rounded-full`}
                  style={{ width: `${item.pct}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Summary Stats */}
      <div className="p-4 border-t border-[#252525]">
        <div className="grid grid-cols-2 gap-3">
          <div className="border border-[#252525] p-2 bg-[#0a0a09]">
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Positive Moves</p>
            <p className="text-sm font-bold text-[#4caf50]">
              {(
                statsData.movetype_percentages["Best"].pct +
                statsData.movetype_percentages["Great"].pct +
                statsData.movetype_percentages["Good"].pct +
                statsData.movetype_percentages["Brilliancy"].pct
              ).toFixed(1)}%
            </p>
          </div>
          <div className="border border-[#252525] p-2 bg-[#0a0a09]">
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Errors</p>
            <p className="text-sm font-bold text-[#d32f2f]">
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