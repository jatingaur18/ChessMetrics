export default function ChessStatsCard({ ratingData }) {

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
    <div className="bg-[#121110] border border-[#252525]">


      {/* Rating Section */}
      <div className="p-4 border-b border-[#252525]">
        <div className="flex justify-between items-center">
          <div>
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Current Rating</p>
            <p className="text-3xl font-bold text-white">{ratingData.last.rating}</p>
            <p className="text-[0.65rem] text-[#555555] mt-0.5 uppercase tracking-wide">RD: {ratingData.last.rd}</p>
          </div>
          <div className="text-right">
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Best Rating</p>
            <p className="text-3xl font-bold text-white">{ratingData.best.rating}</p>
            <p className="text-[0.65rem] text-[#555555] mt-0.5">{formatDate(ratingData.best.date)}</p>
          </div>
        </div>
      </div>

      {/* Win/Loss/Draw Bar */}
      <div className="p-4 border-b border-[#252525]">
        <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">Record ({total} games)</p>
        <div className="flex h-8 border border-[#252525]">
          <div
            className="bg-[#4caf50] border-r border-[#252525] flex items-center justify-center text-xs font-bold text-white"
            style={{ width: `${winPercent}%` }}
          >
            {winPercent > 10 && `${winPercent}%`}
          </div>
          <div
            className="bg-[#d32f2f] border-r border-[#252525] flex items-center justify-center text-xs font-bold text-white"
            style={{ width: `${lossPercent}%` }}
          >
            {lossPercent > 10 && `${lossPercent}%`}
          </div>
          <div
            className="bg-[#505050] flex items-center justify-center text-xs font-bold text-white"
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
              <div className="w-2 h-2 bg-[#4caf50] border border-[#252525]"></div>
              <p className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Wins</p>
            </div>
            <p className="text-sm font-bold text-white">{record.win}</p>
            <p className="text-[0.65rem] text-[#555555]">{winPercent}%</p>
          </div>
          <div>
            <div className="flex items-center justify-center gap-1.5 mb-1">
              <div className="w-2 h-2 bg-[#d32f2f] border border-[#252525]"></div>
              <p className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Losses</p>
            </div>
            <p className="text-sm font-bold text-white">{record.loss}</p>
            <p className="text-[0.65rem] text-[#555555]">{lossPercent}%</p>
          </div>
          <div>
            <div className="flex items-center justify-center gap-1.5 mb-1">
              <div className="w-2 h-2 bg-[#505050] border border-[#252525]"></div>
              <p className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Draws</p>
            </div>
            <p className="text-sm font-bold text-white">{record.draw}</p>
            <p className="text-[0.65rem] text-[#555555]">{drawPercent}%</p>
          </div>
        </div>
      </div>
    </div>
  );
}