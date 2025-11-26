export default function ChessStatsCard({ratingData}) {

    if (!ratingData || !ratingData.record || !ratingData.last || !ratingData.best) {
    return null;  // Render nothing until data arrives
  }
  let record = ratingData.record;
  let total = record.win + record.loss + record.draw;
  let winPercent = ((record.win / total) * 100).toFixed(1);
  let lossPercent = ((record.loss / total) * 100).toFixed(1);
  let drawPercent = ((record.draw / total) * 100).toFixed(1);

  const formatDate = (timestamp) => {
    return new Date(timestamp * 1000).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric'
    });
  };

  return (
    <div className="bg-black border border-gray-700">


      {/* Rating Section */}
      <div className="p-4 border-b border-gray-700">
        <div className="flex justify-between items-center">
          <div>
            <p className="text-xs text-gray-500 mb-1">Current Rating</p>
            <p className="text-2xl font-semibold text-white">{ratingData.last.rating}</p>
            <p className="text-xs text-gray-600 mt-0.5">RD: {ratingData.last.rd}</p>
          </div>
          <div className="text-right">
            <p className="text-xs text-gray-500 mb-1">Best Rating</p>
            <p className="text-2xl font-semibold text-white">{ratingData.best.rating}</p>
            <p className="text-xs text-gray-600 mt-0.5">{formatDate(ratingData.best.date)}</p>
          </div>
        </div>
      </div>

      {/* Win/Loss/Draw Bar */}
      <div className="p-4 border-b border-gray-700">
        <p className="text-xs text-gray-500 mb-3">Record ({total} games)</p>
        <div className="flex h-8 border border-gray-700">
          <div 
            className="bg-green-900 border-r border-gray-700 flex items-center justify-center text-xs font-medium text-gray-200"
            style={{ width: `${winPercent}%` }}
          >
            {winPercent > 10 && `${winPercent}%`}
          </div>
          <div 
            className="bg-red-900 border-r border-gray-700 flex items-center justify-center text-xs font-medium text-gray-200"
            style={{ width: `${lossPercent}%` }}
          >
            {lossPercent > 10 && `${lossPercent}%`}
          </div>
          <div 
            className="bg-gray-700 flex items-center justify-center text-xs font-medium text-gray-200"
            style={{ width: `${drawPercent}%` }}
          >
            {drawPercent > 5 && `${drawPercent}%`}
          </div>
        </div>
      </div>

      {/* Stats Breakdown */}
      <div className="p-4">
        <div className="grid grid-cols-3 gap-3 text-center">
          <div>
            <div className="flex items-center justify-center gap-1.5 mb-1">
              <div className="w-2 h-2 bg-green-900 border border-gray-700"></div>
              <p className="text-xs text-gray-500">Wins</p>
            </div>
            <p className="text-sm font-medium text-gray-200">{record.win}</p>
            <p className="text-xs text-gray-600">{winPercent}%</p>
          </div>
          <div>
            <div className="flex items-center justify-center gap-1.5 mb-1">
              <div className="w-2 h-2 bg-red-900 border border-gray-700"></div>
              <p className="text-xs text-gray-500">Losses</p>
            </div>
            <p className="text-sm font-medium text-gray-200">{record.loss}</p>
            <p className="text-xs text-gray-600">{lossPercent}%</p>
          </div>
          <div>
            <div className="flex items-center justify-center gap-1.5 mb-1">
              <div className="w-2 h-2 bg-gray-700 border border-gray-700"></div>
              <p className="text-xs text-gray-500">Draws</p>
            </div>
            <p className="text-sm font-medium text-gray-200">{record.draw}</p>
            <p className="text-xs text-gray-600">{drawPercent}%</p>
          </div>
        </div>
      </div>
    </div>
  );
}