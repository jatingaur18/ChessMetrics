import { Area, AreaChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { whiteWinAfter } from '../../lib/winpct.js'
import { BAD_LABELS, LABELS } from '../../lib/labels.js'
import ChartTooltip from '../charts/ChartTooltip.jsx'

/**
 * Win% from White's point of view per ply. Click to jump to that ply.
 * moves: game_moves rows. current: ply index (0 = start). phases: analysis.phases
 */
export default function EvalGraph({ moves, current, onSelect, phases, height = 140 }) {
  if (!moves?.length) return null
  const data = [{ ply: 0, win: 50, san: 'Start' }]
  for (const m of moves) {
    const w = whiteWinAfter(m)
    data.push({ ply: m.ply, win: w === null ? null : Math.round(w * 10) / 10, san: m.san, label: m.label, color: m.color })
  }
  const bad = data.filter((d) => d.label && BAD_LABELS.has(d.label) && d.label !== 'inaccuracy' && d.win !== null)

  const handleClick = (state) => {
    const byLabel = Number(state?.activeLabel)
    const idx = Number(state?.activeTooltipIndex)
    const ply = Number.isFinite(byLabel) ? byLabel : data[idx]?.ply
    if (Number.isFinite(ply)) onSelect?.(ply)
  }

  return (
    <div
      className="w-full rounded-md overflow-hidden border border-line cursor-pointer"
      style={{ height, backgroundColor: 'var(--chart-black-area)' }}
      role="img"
      aria-label="Evaluation graph: White's winning chances per move. Click a point to jump to that move."
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 0, right: 0, left: 0, bottom: 0 }} onClick={handleClick}>
          <XAxis dataKey="ply" type="number" domain={[0, data.length - 1]} hide />
          <YAxis domain={[0, 100]} hide />
          <Tooltip
            cursor={{ stroke: 'var(--accent)', strokeWidth: 1 }}
            content={
              <ChartTooltip
                labelFormat={(ply, payload) => {
                  const d = payload?.[0]?.payload
                  if (!ply) return 'Start position'
                  const n = Math.ceil(ply / 2)
                  return `${n}${d?.color === 'black' ? '…' : '.'} ${d?.san ?? ''}`
                }}
                format={(v) => `${Number(v).toFixed(0)}%`}
              />
            }
          />
          <Area
            type="monotone"
            dataKey="win"
            name="White win%"
            stroke="var(--chart-axis)"
            strokeWidth={1}
            fill="var(--chart-white-area)"
            fillOpacity={1}
            baseValue={0}
            isAnimationActive={false}
            connectNulls
          />
          <ReferenceLine y={50} stroke="var(--chart-text)" strokeDasharray="3 3" strokeOpacity={0.6} />
          {phases?.middle_ply ? <ReferenceLine x={phases.middle_ply} stroke="var(--chart-3)" strokeDasharray="2 4" /> : null}
          {phases?.end_ply ? <ReferenceLine x={phases.end_ply} stroke="var(--chart-3)" strokeDasharray="2 4" /> : null}
          {bad.map((d) => (
            <ReferenceDot
              key={d.ply}
              x={d.ply}
              y={d.win}
              r={4}
              fill={LABELS[d.label]?.bg}
              stroke="var(--bg-card)"
              strokeWidth={2}
              ifOverflow="visible"
            />
          ))}
          <ReferenceLine x={current} stroke="var(--accent)" strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
