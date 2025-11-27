import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

export default function ChessAccuracyStats({ statsData }) {

  const yearData = Object.entries(statsData.avg_accuracy_per_year).map(([year, accuracy]) => ({
    year,
    accuracy: parseFloat(accuracy.toFixed(1))
  }));

  const phaseData = Object.entries(statsData.avg_accuracy_per_phase).map(([phase, accuracy]) => ({
    phase,
    accuracy: parseFloat(accuracy.toFixed(1))
  }));

  const CustomTooltip = ({ active, payload }) => {
    if (active && payload && payload.length) {
      return (
        <div className="bg-[#121110] border border-[#252525] p-2 text-xs">
          <p className="text-white font-semibold">{payload[0].value}%</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="bg-[#121110] border border-[#252525] w-full">
      {/* Header with Overall Accuracy */}
      <div className="p-4 border-b border-[#252525]">
        <div className="flex justify-between items-center">
          <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider">Accuracy Analysis</h3>
          <div className="text-right">
            <p className="text-[0.65rem] text-[#8e8e8e] mb-1 uppercase tracking-wider font-medium">Overall Average</p>
            <p className="text-3xl font-bold text-white">{statsData.overall_avg_accuracy.toFixed(1)}%</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-[#252525]">
        {/* Accuracy by Phase */}
        <div className="p-4">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">By Game Phase</p>
          <div className="space-y-3">
            {phaseData.map((item) => (
              <div key={item.phase}>
                <div className="flex justify-between items-center mb-1">
                  <span className="text-xs text-[#9ca3af] font-medium">{item.phase}</span>
                  <span className="text-sm font-bold text-white">{item.accuracy}%</span>
                </div>
                <div className="w-full bg-[#202020] h-1.5 rounded-full border border-[#252525]">
                  <div
                    className="bg-[#4caf50] h-full rounded-full"
                    style={{ width: `${(item.accuracy / 100) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Accuracy Trend by Year */}
        <div className="p-4">
          <p className="text-[0.65rem] text-[#8e8e8e] mb-3 uppercase tracking-wider font-medium">Yearly Trend</p>
          <div className="h-32">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={yearData} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252525" />
                <XAxis
                  dataKey="year"
                  tick={{ fill: '#9ca3af', fontSize: 10 }}
                  stroke="#333333"
                />
                <YAxis
                  domain={[60, 75]}
                  tick={{ fill: '#9ca3af', fontSize: 10 }}
                  stroke="#333333"
                />
                <Tooltip content={<CustomTooltip />} />
                <Line
                  type="monotone"
                  dataKey="accuracy"
                  stroke="#4caf50"
                  strokeWidth={2}
                  dot={{ fill: '#4caf50', r: 4, strokeWidth: 2, stroke: '#121110' }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}