import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { usePhases } from '../api/hooks.js'
import { adaptPhases } from '../adapters/phases.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { num, pct, titleCase } from '../lib/format.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import StatTile from '../components/ui/StatTile.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import { Empty, QueryState } from '../components/ui/States.jsx'
import ChartTooltip from '../components/charts/ChartTooltip.jsx'
import { PHASE_COLORS, axisProps, gridProps } from '../components/charts/chartTheme.js'

export default function PhasesPage() {
  const [tc, setTc] = useSearchParam('tc')
  const q = usePhases({ time_class: tc || undefined })

  return (
    <div>
      <PageHeader title="Phases" description="How well you play the opening, middlegame and endgame, and how that is changing.">
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>
      <QueryState query={q}>
        {(raw) => {
          const vm = adaptPhases(raw)
          const hasRates = vm.phases.some((p) => p.blunderRate != null || p.mistakeRate != null)
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {vm.phases.map((p) => (
                  <StatTile
                    key={p.phase}
                    label={`${titleCase(p.phase)} accuracy`}
                    value={pct(p.accuracy)}
                    hint={p.reached != null ? `Reached in ${num(p.reached)} games${p.reachedPct != null ? ` (${pct(p.reachedPct, 0)})` : ''}` : undefined}
                  />
                ))}
              </div>

              <Panel title="Accuracy per phase over time">
                {vm.trend.length ? (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={vm.trend} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                        <CartesianGrid {...gridProps} />
                        <XAxis dataKey="period" {...axisProps} minTickGap={24} />
                        <YAxis {...axisProps} domain={['dataMin - 3', 'dataMax + 3']} tickFormatter={(v) => Math.round(v)} width={44} />
                        <Tooltip content={<ChartTooltip format={(v) => pct(v)} />} />
                        <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />
                        {['opening', 'middlegame', 'endgame'].map((ph) => (
                          <Line isAnimationActive={false} key={ph} type="monotone" dataKey={ph} name={titleCase(ph)} stroke={PHASE_COLORS[ph]} strokeWidth={2} dot={false} connectNulls />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <Empty title="Not enough history for a trend yet" />
                )}
              </Panel>

              {hasRates && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <Panel title="Errors per 100 moves">
                    <div className="h-60">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={vm.phases.map((p) => ({ ...p, name: titleCase(p.phase) }))} margin={{ top: 8, right: 12, left: -8, bottom: 0 }} barGap={2}>
                          <CartesianGrid {...gridProps} />
                          <XAxis dataKey="name" {...axisProps} />
                          <YAxis {...axisProps} width={40} />
                          <Tooltip cursor={{ fill: 'var(--bg-hover)' }} content={<ChartTooltip format={(v) => num(v, 1)} />} />
                          <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />
                          <Bar isAnimationActive={false} dataKey="mistakeRate" name="Mistakes" fill="var(--chart-4)" radius={[4, 4, 0, 0]} />
                          <Bar isAnimationActive={false} dataKey="blunderRate" name="Blunders" fill="var(--chart-2)" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </Panel>
                  <Panel title="Table" bodyClassName="">
                    <div className="overflow-x-auto">
                      <table className="table-base">
                        <thead>
                          <tr>
                            <th scope="col">Phase</th>
                            <th scope="col">Accuracy</th>
                            <th scope="col">Games reached</th>
                            <th scope="col">Mistakes /100</th>
                            <th scope="col">Blunders /100</th>
                          </tr>
                        </thead>
                        <tbody>
                          {vm.phases.map((p) => (
                            <tr key={p.phase}>
                              <td className="text-fg">{titleCase(p.phase)}</td>
                              <td>{pct(p.accuracy)}</td>
                              <td>{num(p.reached)}</td>
                              <td>{num(p.mistakeRate, 1)}</td>
                              <td>{num(p.blunderRate, 1)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Panel>
                </div>
              )}
            </div>
          )
        }}
      </QueryState>
    </div>
  )
}
