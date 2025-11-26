import { useState } from 'react';

export default function ChessOpeningStats({ statsData }) {

  const [selectedOpening, setSelectedOpening] = useState("English Opening Kings English Variation");

  const openingsList = Object.keys(statsData.opening_percentages);
  const currentStats = statsData.opening_percentages[selectedOpening];
  const currentFollowup = statsData.opening_best_followups[selectedOpening];

  return (
    <div className="bg-black border border-gray-700 w-full">
      {/* Header */}
      <div className="p-4 border-b border-gray-700">
        <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Opening Repertoire</h3>
      </div>

      <div className="grid grid-cols-2 divide-x divide-gray-700">
        {/* Left - Opening List */}
        <div className="p-4">
          <p className="text-xs text-gray-500 mb-3">Top 5 Openings</p>
          <div className="space-y-2">
            {openingsList.map((opening) => {
              const stats = statsData.opening_percentages[opening];
              const isSelected = opening === selectedOpening;
              return (
                <button
                  key={opening}
                  onClick={() => setSelectedOpening(opening)}
                  className={`w-full text-left p-2 border border-gray-700 transition-colors ${
                    isSelected ? 'bg-gray-800' : 'bg-black hover:bg-gray-900'
                  }`}
                >
                  <p className="text-xs text-gray-300 mb-1 truncate">{opening}</p>
                  <div className="flex justify-between items-center">
                    <span className="text-xs text-gray-600">{stats.count} games</span>
                    <span className="text-xs text-gray-400">{stats.win_pct.toFixed(1)}% win</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right - Details */}
        <div className="p-4">
          <p className="text-xs text-gray-500 mb-3">Performance Details</p>
          
          {/* Win/Loss/Draw Distribution */}
          <div className="mb-4">
            <div className="flex h-6 border border-gray-700 mb-2">
              <div 
                className="bg-green-900 flex items-center justify-center text-xs font-medium text-gray-200"
                style={{ width: `${currentStats.win_pct}%` }}
              >
                {currentStats.win_pct > 15 && `${currentStats.win_pct.toFixed(0)}%`}
              </div>
              <div 
                className="bg-red-900 flex items-center justify-center text-xs font-medium text-gray-200"
                style={{ width: `${currentStats.loss_pct}%` }}
              >
                {currentStats.loss_pct > 15 && `${currentStats.loss_pct.toFixed(0)}%`}
              </div>
              <div 
                className="bg-gray-700 flex items-center justify-center text-xs font-medium text-gray-200"
                style={{ width: `${currentStats.draw_pct}%` }}
              >
                {currentStats.draw_pct > 10 && `${currentStats.draw_pct.toFixed(0)}%`}
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div>
                <span className="text-green-400">{currentStats.win_pct.toFixed(1)}%</span>
                <p className="text-gray-600">Win</p>
              </div>
              <div>
                <span className="text-red-400">{currentStats.loss_pct.toFixed(1)}%</span>
                <p className="text-gray-600">Loss</p>
              </div>
              <div>
                <span className="text-gray-400">{currentStats.draw_pct.toFixed(1)}%</span>
                <p className="text-gray-600">Draw</p>
              </div>
            </div>
          </div>

          {/* Best Follow-up */}
          <div className="border border-gray-700 p-3">
            <div className="flex justify-between items-center mb-2">
              <p className="text-xs text-gray-500">Best Follow-up</p>
              <span className="text-xs text-gray-400">{currentFollowup.avg_accuracy.toFixed(1)}% accuracy</span>
            </div>
            <p className="text-xs text-gray-300 font-mono">{currentFollowup.sequence}</p>
          </div>
        </div>
      </div>
    </div>
  );
}