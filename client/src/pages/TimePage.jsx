import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useTimeStats } from '../api/hooks.js'
import { adaptTime } from '../adapters/time.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { fmtSeconds, num, pct, titleCase } from '../lib/format.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import StatTile from '../components/ui/StatTile.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import { Empty, QueryState } from '../components/ui/States.jsx'
import ChartTooltip from '../components/charts/ChartTooltip.jsx'
import { axisProps, gridProps } from '../components/charts/chartTheme.js'

export default function TimePage() {
  const [tc, setTc] = useSearchParam('tc')
  const q = useTimeStats({ time_class: tc || undefined })

  return (
    <div>
      <PageHeader title="Time" description="How the clock affects your play: error rate by time left, how you spend time, and flag losses.">
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>
      <QueryState query={q}>
        {(raw) => {
          const vm = adaptTime(raw)
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatTile label="Lost on time" value={num(vm.flag.losses)} hint={vm.flag.lossPct != null ? `${pct(vm.flag.lossPct, 0)} of losses` : undefined} tone={vm.flag.lossPct > 20 ? 'bad' : undefined} />
                <StatTile label="Won on time" value={num(vm.flag.wins)} />
                {vm.byPhase.slice(0, 2).map((p) => (
                  <StatTile key={p.phase} label={`Avg move, ${p.phase}`} value={p.avgTime == null ? '–' : fmtSeconds(p.avgTime)} hint={p.share != null ? `${pct(p.share, 0)} of your time` : undefined} />
                ))}
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                <Panel title="Errors per 100 moves by clock left" subtitle="Clock left as % of the starting time">
                  {vm.bands.length ? (
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={vm.bands} margin={{ top: 8, right: 12, left: -8, bottom: 0 }} barGap={2}>
                          <CartesianGrid {...gridProps} />
                          <XAxis dataKey="band" {...axisProps} />
                          <YAxis {...axisProps} width={40} />
                          <Tooltip cursor={{ fill: 'var(--bg-hover)' }} content={<ChartTooltip format={(v) => num(v, 1)} />} />
                          <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />
                          <Bar isAnimationActive={false} dataKey="mistakeRate" name="Mistakes" fill="var(--chart-4)" radius={[4, 4, 0, 0]} />
                          <Bar isAnimationActive={false} dataKey="blunderRate" name="Blunders" fill="var(--chart-2)" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <Empty title="No clock data yet" />
                  )}
                </Panel>

                <Panel title="Time use by move number" subtitle="Average seconds spent per move">
                  {vm.timeUse.length ? (
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={vm.timeUse} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                          <CartesianGrid {...gridProps} />
                          <XAxis dataKey="move" {...axisProps} />
                          <YAxis {...axisProps} width={40} />
                          <Tooltip content={<ChartTooltip labelFormat={(m) => `Move ${m}`} format={(v) => fmtSeconds(v)} />} />
                          <Line isAnimationActive={false} type="monotone" dataKey="avgTime" name="Avg time" stroke="var(--chart-1)" strokeWidth={2} dot={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <Empty title="No clock data yet" />
                  )}
                </Panel>
              </div>

              {vm.bands.length > 0 && (
                <Panel title="Clock bands" bodyClassName="">
                  <div className="overflow-x-auto">
                    <table className="table-base">
                      <thead>
                        <tr>
                          <th scope="col">Clock left</th>
                          <th scope="col">Moves</th>
                          <th scope="col">Accuracy</th>
                          <th scope="col">Mistakes /100</th>
                          <th scope="col">Blunders /100</th>
                        </tr>
                      </thead>
                      <tbody>
                        {vm.bands.map((b) => (
                          <tr key={b.band}>
                            <td className="text-fg">{b.band}</td>
                            <td>{num(b.moves)}</td>
                            <td>{pct(b.accuracy)}</td>
                            <td>{num(b.mistakeRate, 1)}</td>
                            <td>{num(b.blunderRate, 1)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
              )}

              {vm.byPhase.some((p) => p.avgTime != null) && (
                <Panel title="Time by phase" bodyClassName="">
                  <div className="overflow-x-auto">
                    <table className="table-base">
                      <thead>
                        <tr>
                          <th scope="col">Phase</th>
                          <th scope="col">Avg per move</th>
                          <th scope="col">Share of time</th>
                        </tr>
                      </thead>
                      <tbody>
                        {vm.byPhase.map((p) => (
                          <tr key={p.phase}>
                            <td className="text-fg">{titleCase(p.phase)}</td>
                            <td>{p.avgTime == null ? '–' : fmtSeconds(p.avgTime)}</td>
                            <td>{pct(p.share, 0)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
              )}
            </div>
          )
        }}
      </QueryState>
    </div>
  )
}
