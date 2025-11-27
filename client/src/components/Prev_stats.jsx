import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, PieChart, ReferenceLine, Pie, Legend } from 'recharts';

export default function ChessDetailedStats({ statsData }) {

  const winData = Object.entries(statsData.win_by_type).map(([type, count]) => ({
    name: type.charAt(0).toUpperCase() + type.slice(1),
    value: count,
    fill: type === 'resignation' ? '#166534' : type === 'checkmate' ? '#4caf50' : '#81c784'
  }));

  const lossData = Object.entries(statsData.loss_by_type).map(([type, count]) => ({
    name: type.charAt(0).toUpperCase() + type.slice(1),
    value: count,
    fill: type === 'checkmate' ? '#7F1D1D' : type === 'resignation' ? '#d32f2f' : '#ef4444'
  }));

  const createBrackets = () => {
    const allGames = {};

    Object.entries(statsData.opponent_bracket_stats).forEach(([bracket, stats]) => {
      const min = parseInt(bracket.split('-')[0]);
      const newBracketMin = Math.floor(min / 200) * 200;
      const newBracket = `${newBracketMin}-${newBracketMin + 199}`;

      if (!allGames[newBracket]) {
        allGames[newBracket] = { win: 0, loss: 0, draw: 0, count: 0 };
      }

      allGames[newBracket].win += stats.win || 0;
      allGames[newBracket].loss += stats.loss || 0;
      allGames[newBracket].draw += stats.draw || 0;
      allGames[newBracket].count += stats.count || 0;
    });

    return allGames;
  };

  const bracketData = Object.entries(createBrackets())
    .map(([bracket, stats]) => ({
      bracket,
      win: stats.win,
      loss: stats.loss,
      draw: stats.draw,
      count: stats.count,
      winRate: ((stats.win || 0) / stats.count * 100).toFixed(1)
    }))
    .filter(item => item.count >= 5)
    .sort((a, b) => {
      const aMin = parseInt(a.bracket.split('-')[0]);
      const bMin = parseInt(b.bracket.split('-')[0]);
      return aMin - bMin;
    });

  const CustomTooltip = ({ active, payload }) => {
    if (active && payload && payload.length) {
      return (
        <div className="bg-[#121110] border border-[#252525] p-2 text-xs">
          <p className="text-white font-semibold mb-1">{payload[0].payload.bracket}</p>
          <p className="text-[#4caf50]">Wins: {payload[0].payload.win}</p>
          <p className="text-[#d32f2f]">Losses: {payload[0].payload.loss}</p>
          <p className="text-[#9ca3af]">Draws: {payload[0].payload.draw}</p>
          <p className="text-[#555555] mt-1">Total: {payload[0].payload.count}</p>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="bg-[#121110] border border-[#252525] w-full p-4">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div>
          <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider mb-4">
            Game Outcomes (Wins + Losses)
          </h3>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>

                <YAxis type="number" domain={[0, 1]} hide />

                <Pie
                  data={winData}
                  cx="50%"
                  cy="50%"
                  startAngle={180}
                  endAngle={0}
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={1}
                  dataKey="value"
                >
                  {winData.map((entry, i) => (
                    <Cell key={i} fill={entry.fill} />
                  ))}
                </Pie>

                <Pie
                  data={lossData}
                  cx="50%"
                  cy="50%"
                  startAngle={0}
                  endAngle={-180}
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={1}
                  dataKey="value"
                >
                  {lossData.map((entry, i) => (
                    <Cell key={i} fill={entry.fill} />
                  ))}
                </Pie>

                <ReferenceLine
                  y={0.5}
                  stroke="#6B7280"
                  strokeWidth={1}
                />

                <Tooltip
                  contentStyle={{
                    backgroundColor: "#121110",
                    border: "1px solid #252525",
                    borderRadius: "4px",
                  }}
                  itemStyle={{ color: "#ffffff", fontSize: "12px" }}
                />

              </PieChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-2 flex justify-around text-xs">

            <div className="flex gap-4 text-[#4caf50]">
              {winData.map((item) => (
                <div key={item.name} className="flex items-center gap-1">
                  <span
                    className="inline-block w-2 h-2 rounded-full"
                    style={{ background: item.fill }}
                  />
                  {item.name}
                </div>
              ))}
            </div>

            {/* LOSS LEGEND */}
            <div className="flex gap-4 text-[#d32f2f]">
              {lossData.map((item) => (
                <div key={item.name} className="flex items-center gap-1">
                  <span
                    className="inline-block w-2 h-2 rounded-full"
                    style={{ background: item.fill }}
                  />
                  {item.name}
                </div>
              ))}
            </div>

          </div>
        </div>



        <div>
          <h3 className="text-[0.65rem] font-medium text-[#8e8e8e] uppercase tracking-wider mb-4">Performance vs Rating Brackets (200-point ranges)</h3>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bracketData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252525" />
                <XAxis
                  dataKey="bracket"
                  tick={{ fill: '#9ca3af', fontSize: 10 }}
                  stroke="#333333"
                />
                <YAxis
                  tick={{ fill: '#9ca3af', fontSize: 10 }}
                  stroke="#333333"
                />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="win" stackId="a" fill="#166534" />
                <Bar dataKey="loss" stackId="a" fill="#7F1D1D" />
                <Bar dataKey="draw" stackId="a" fill="#505050" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}