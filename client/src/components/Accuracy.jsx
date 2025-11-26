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
        <div className="bg-gray-900 border border-gray-700 p-2 text-xs">
          <p className="text-gray-300">{payload[0].value}%</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="bg-black border border-gray-700 w-full">
      {/* Header with Overall Accuracy */}
      <div className="p-4 border-b border-gray-700">
        <div className="flex justify-between items-center">
          <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wider">Accuracy Analysis</h3>
          <div className="text-right">
            <p className="text-xs text-gray-500 mb-1">Overall Average</p>
            <p className="text-2xl font-semibold text-white">{statsData.overall_avg_accuracy.toFixed(1)}%</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-gray-700">
        {/* Accuracy by Phase */}
        <div className="p-4">
          <p className="text-xs text-gray-500 mb-3">By Game Phase</p>
          <div className="space-y-3">
            {phaseData.map((item) => (
              <div key={item.phase}>
                <div className="flex justify-between items-center mb-1">
                  <span className="text-xs text-gray-400">{item.phase}</span>
                  <span className="text-sm font-medium text-gray-200">{item.accuracy}%</span>
                </div>
                <div className="w-full bg-gray-800 h-1.5 border border-gray-700">
                  <div
                    className="bg-green-600 h-full"
                    style={{ width: `${(item.accuracy / 100) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Accuracy Trend by Year */}
        <div className="p-4">
          <p className="text-xs text-gray-500 mb-3">Yearly Trend</p>
          <div className="h-32">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={yearData} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                <XAxis
                  dataKey="year"
                  tick={{ fill: '#9CA3AF', fontSize: 10 }}
                  stroke="#4B5563"
                />
                <YAxis
                  domain={[60, 75]}
                  tick={{ fill: '#9CA3AF', fontSize: 10 }}
                  stroke="#4B5563"
                />
                <Tooltip content={<CustomTooltip />} />
                <Line
                  type="monotone"
                  dataKey="accuracy"
                  stroke="#4e7837"
                  strokeWidth={2}
                  dot={{ fill: '#6B7280', r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}