import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useEndgames } from '../api/hooks.js'
import { adaptEndgames } from '../adapters/endgames.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { fmtDate, gameHref, num, pct, titleCase } from '../lib/format.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import StatTile from '../components/ui/StatTile.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import { Empty, QueryState } from '../components/ui/States.jsx'
import ChartTooltip from '../components/charts/ChartTooltip.jsx'
import { axisProps, gridProps } from '../components/charts/chartTheme.js'

const rate = (v, n) => (v == null ? '–' : `${pct(v, 0)}${n != null ? ` (${n})` : ''}`)

export default function EndgamesPage() {
  const [tc, setTc] = useSearchParam('tc')
  const q = useEndgames({ time_class: tc || undefined })

  return (
    <div>
      <PageHeader title="Endgames" description="Accuracy by endgame type, how often you convert winning positions and save losing ones.">
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>
      <QueryState query={q}>
        {(raw) => {
          const vm = adaptEndgames(raw)
          const chartData = vm.types.slice(0, 8).map((t) => ({ ...t, name: titleCase(t.type) }))
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatTile label="Endgames reached" value={num(vm.overall.games)} />
                <StatTile label="Endgame accuracy" value={pct(vm.overall.accuracy)} />
                <StatTile label="Conversion" value={pct(vm.overall.conversion, 0)} hint="Wins from winning positions" />
                <StatTile label="Saves" value={pct(vm.overall.save, 0)} hint="Draws or wins from losing positions" />
              </div>

              <Panel title="Conversion and saves by type">
                {chartData.length ? (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 8, right: 12, left: -8, bottom: 0 }} barGap={2}>
                        <CartesianGrid {...gridProps} />
                        <XAxis dataKey="name" {...axisProps} interval={0} angle={-20} textAnchor="end" height={56} />
                        <YAxis {...axisProps} domain={[0, 100]} width={40} tickFormatter={(v) => `${v}%`} />
                        <Tooltip cursor={{ fill: 'var(--bg-hover)' }} content={<ChartTooltip format={(v) => pct(v, 0)} />} />
                        <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />
                        <Bar isAnimationActive={false} dataKey="conversion" name="Conversion" fill="var(--chart-1)" radius={[4, 4, 0, 0]} />
                        <Bar isAnimationActive={false} dataKey="save" name="Saves" fill="var(--chart-3)" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <Empty title="No endgames reached yet" />
                )}
              </Panel>

              <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-4">
                <Panel title="By endgame type" bodyClassName="">
                  {vm.types.length ? (
                    <div className="overflow-x-auto">
                      <table className="table-base">
                        <thead>
                          <tr>
                            <th scope="col">Type</th>
                            <th scope="col">Games</th>
                            <th scope="col">Accuracy</th>
                            <th scope="col">Conversion</th>
                            <th scope="col">Saves</th>
                            <th scope="col">Score</th>
                          </tr>
                        </thead>
                        <tbody>
                          {vm.types.map((t) => (
                            <tr key={t.type}>
                              <td className="text-fg">{titleCase(t.type)}</td>
                              <td>{num(t.games)}</td>
                              <td>{pct(t.accuracy)}</td>
                              <td>{rate(t.conversion, t.conversionN)}</td>
                              <td>{rate(t.save, t.saveN)}</td>
                              <td>{pct(t.score, 0)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty />
                  )}
                </Panel>

                <Panel title="Blown wins" subtitle="Winning endgames that slipped away">
                  {vm.blown.length ? (
                    <ul className="divide-y divide-line">
                      {vm.blown.map((b, i) => (
                        <li key={`${b.gameId}-${i}`} className="py-2 flex items-center justify-between gap-2 text-sm">
                          <span className="min-w-0">
                            <span className="text-fg">{b.label ? `vs ${b.label}` : 'Game'}</span>
                            <span className="text-fg3 text-xs ml-2">
                              {b.type ? titleCase(b.type) : ''} {b.endTime ? `· ${fmtDate(b.endTime)}` : ''}
                            </span>
                          </span>
                          <Link to={gameHref(b.gameId, b.ply)} className="text-accent text-xs underline shrink-0">
                            Review
                          </Link>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <Empty title="No blown wins. Nice." />
                  )}
                </Panel>
              </div>
            </div>
          )
        }}
      </QueryState>
    </div>
  )
}
