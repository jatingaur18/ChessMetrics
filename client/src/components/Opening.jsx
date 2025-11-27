import { useState } from 'react';

export default function ChessOpeningStats({ statsData }) {

  const [selectedOpening, setSelectedOpening] = useState("English Opening Kings English Variation");

  const openingsList = Object.keys(statsData.opening_percentages);
  const currentStats = statsData.opening_percentages[selectedOpening];
  const currentFollowup = statsData.opening_best_followups[selectedOpening];

  return (
    <div className="bg-[#121110] border border-[#252525] w-full">
      <div className="p-4 border-b border-[#252525]">
        <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Opening Repertoire</h3>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-[#252525]">
        <div className="p-4">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">Top 5 Openings</p>
          <div className="space-y-2">
            {openingsList.map((opening) => {
              const stats = statsData.opening_percentages[opening];
              const isSelected = opening === selectedOpening;
              return (
                <button
                  key={opening}
                  onClick={() => setSelectedOpening(opening)}
                  className={`w-full text-left p-2 border transition-colors ${isSelected ? 'bg-[#1a1918] border-[#333333]' : 'bg-[#121110] border-[#252525] hover:bg-[#1a1918]'
                    }`}
                >
                  <p className="text-xs text-white mb-1 truncate font-medium">{opening}</p>
                  <div className="flex justify-between items-center">
                    <span className="text-[0.65rem] text-[#555555]">{stats.count} games</span>
                    <span className="text-xs text-[#9ca3af] font-semibold">{stats.win_pct.toFixed(1)}% win</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="p-4">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">Performance Details</p>

          <div className="mb-4">
            <div className="flex h-6 border border-[#252525] mb-2">
              <div
                className="bg-[#4caf50] flex items-center justify-center text-xs font-bold text-white"
                style={{ width: `${currentStats.win_pct}%` }}
              >
                {currentStats.win_pct > 15 && `${currentStats.win_pct.toFixed(0)}%`}
              </div>
              <div
                className="bg-[#d32f2f] flex items-center justify-center text-xs font-bold text-white"
                style={{ width: `${currentStats.loss_pct}%` }}
              >
                {currentStats.loss_pct > 15 && `${currentStats.loss_pct.toFixed(0)}%`}
              </div>
              <div
                className="bg-[#505050] flex items-center justify-center text-xs font-bold text-white"
                style={{ width: `${currentStats.draw_pct}%` }}
              >
                {currentStats.draw_pct > 10 && `${currentStats.draw_pct.toFixed(0)}%`}
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div>
                <span className="text-[#4caf50] font-bold">{currentStats.win_pct.toFixed(1)}%</span>
                <p className="text-[#555555] text-[0.65rem] uppercase tracking-wide">Win</p>
              </div>
              <div>
                <span className="text-[#d32f2f] font-bold">{currentStats.loss_pct.toFixed(1)}%</span>
                <p className="text-[#555555] text-[0.65rem] uppercase tracking-wide">Loss</p>
              </div>
              <div>
                <span className="text-[#9ca3af] font-bold">{currentStats.draw_pct.toFixed(1)}%</span>
                <p className="text-[#555555] text-[0.65rem] uppercase tracking-wide">Draw</p>
              </div>
            </div>
          </div>

          <div className="border border-[#252525] p-3 bg-[#0a0a09]">
            <div className="flex justify-between items-center mb-2">
              <p className="text-[0.65rem] text-[#8e8e8e] uppercase tracking-wider font-medium">Best Follow-up</p>
              <span className="text-xs text-[#9ca3af] font-semibold">{currentFollowup.avg_accuracy.toFixed(1)}% accuracy</span>
            </div>
            <p className="text-xs text-white font-mono">{currentFollowup.sequence}</p>
          </div>
        </div>
      </div>
    </div>
  );
}