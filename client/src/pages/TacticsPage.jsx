import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useTactics } from '../api/hooks.js'
import { adaptTactics } from '../adapters/tactics.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { gameHref, num, pct, titleCase } from '../lib/format.js'
import { uciToMove } from '../lib/chess.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import StatTile from '../components/ui/StatTile.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import MotifChip from '../components/ui/MotifChip.jsx'
import Board from '../components/chess/Board.jsx'
import { Empty, QueryState } from '../components/ui/States.jsx'
import ChartTooltip from '../components/charts/ChartTooltip.jsx'
import { axisProps } from '../components/charts/chartTheme.js'

export default function TacticsPage() {
  const [tc, setTc] = useSearchParam('tc')
  const q = useTactics({ time_class: tc || undefined })

  return (
    <div>
      <PageHeader title="Tactics" description="Tactics you missed (you had it) and allowed (your opponent had it), by motif.">
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>
      <QueryState query={q}>
        {(raw) => {
          const vm = adaptTactics(raw)
          const chart = vm.motifs.slice(0, 10).map((m) => ({ ...m, name: titleCase(m.motif) }))
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatTile label="Awareness" value={pct(vm.awareness, 0)} hint="Opponent mistakes you punished" />
                <StatTile label="Luck" value={pct(vm.luck, 0)} hint="Your mistakes that went unpunished" />
                <StatTile label="Missed / 100 moves" value={num(vm.missedPer100, 1)} />
                <StatTile label="Allowed / 100 moves" value={num(vm.allowedPer100, 1)} />
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                <Panel title="Missed vs allowed by motif">
                  {chart.length ? (
                    <div style={{ height: Math.max(200, chart.length * 34 + 40) }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chart} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }} barGap={2}>
                          <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                          <XAxis type="number" {...axisProps} allowDecimals={false} />
                          <YAxis type="category" dataKey="name" {...axisProps} width={110} />
                          <Tooltip cursor={{ fill: 'var(--bg-hover)' }} content={<ChartTooltip />} />
                          <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />
                          <Bar isAnimationActive={false} dataKey="missed" name="Missed" fill="var(--chart-1)" radius={[0, 4, 4, 0]} />
                          <Bar isAnimationActive={false} dataKey="allowed" name="Allowed" fill="var(--chart-2)" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <Empty title="No tactical mistakes found yet" />
                  )}
                </Panel>

                <Panel title="By motif" bodyClassName="">
                  {vm.motifs.length ? (
                    <div className="overflow-x-auto">
                      <table className="table-base">
                        <thead>
                          <tr>
                            <th scope="col">Motif</th>
                            <th scope="col">Missed</th>
                            <th scope="col">Allowed</th>
                            <th scope="col">
                              <span className="sr-only">Drill</span>
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {vm.motifs.map((m) => (
                            <tr key={m.motif}>
                              <td className="text-fg">{titleCase(m.motif)}</td>
                              <td>{m.missed}</td>
                              <td>{m.allowed}</td>
                              <td className="text-right">
                                <Link to={`/practice?motif=${encodeURIComponent(m.motif)}`} className="text-accent text-xs underline">
                                  Practise
                                </Link>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty />
                  )}
                </Panel>
              </div>

              {vm.examples.length > 0 && (
                <Panel title="Example positions">
                  <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    {vm.examples.slice(0, 8).map((e, i) => {
                      const best = uciToMove(e.bestUci)
                      return (
                        <li key={e.mistakeId ?? i} className="space-y-2">
                          {e.fen && (
                            <Board
                              id={`tactic-${i}`}
                              fen={e.fen}
                              orientation={e.color || 'white'}
                              arrows={best ? [{ from: best.from, to: best.to }] : []}
                              label={`Example position ${i + 1}`}
                              animationMs={0}
                            />
                          )}
                          <div className="flex flex-wrap gap-1">
                            {e.kind && <MotifChip motif={e.kind === 'allowed_tactic' ? 'allowed' : e.kind === 'missed_tactic' ? 'missed' : e.kind} active />}
                            {e.motifs.map((m) => (
                              <MotifChip key={m} motif={m} />
                            ))}
                          </div>
                          <p className="text-xs text-fg3">
                            You played {e.playedSan ?? '?'}.{' '}
                            {e.gameId && (
                              <Link to={gameHref(e.gameId, e.ply)} className="text-accent underline">
                                Open game
                              </Link>
                            )}
                          </p>
                        </li>
                      )
                    })}
                  </ul>
                </Panel>
              )}
            </div>
          )
        }}
      </QueryState>
    </div>
  )
}
