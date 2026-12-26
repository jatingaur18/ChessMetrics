import { Link } from 'react-router-dom'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ArrowRight, Flame, Puzzle } from 'lucide-react'
import { isSyncBusy, useOverview, usePracticeStats, useSyncStatus, useWeaknesses } from '../api/hooks.js'
import { adaptOverview } from '../adapters/overview.js'
import { adaptWeaknesses } from '../adapters/weaknesses.js'
import { usePlayerContext } from '../state/player.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { TIME_CLASSES, num, pct, titleCase } from '../lib/format.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import StatTile from '../components/ui/StatTile.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import { Empty, ErrorState, Loading } from '../components/ui/States.jsx'
import ChartTooltip from '../components/charts/ChartTooltip.jsx'
import { SERIES, axisProps, gridProps } from '../components/charts/chartTheme.js'
import WeaknessCard from '../components/WeaknessCard.jsx'

const seriesColor = (tc) => SERIES[Math.max(0, TIME_CLASSES.indexOf(tc))] ?? SERIES[0]

export default function OverviewPage() {
  const { player } = usePlayerContext()
  const [tc, setTc] = useSearchParam('tc')
  const overview = useOverview({ time_class: tc || undefined })
  const weaknesses = useWeaknesses({ time_class: tc || undefined })
  const vm = adaptOverview(overview.data, player)
  const sync = useSyncStatus().data?.players?.find((p) => p.player_id === player?.player_id)
  const filling = isSyncBusy(sync)
    ? `Analysing your games (${num(sync.analysed)} of ${num(Math.max(sync.imported ?? 0, sync.games_total ?? 0))} done). This fills in as they finish.`
    : null
  const top = adaptWeaknesses(weaknesses.data).slice(0, 3)

  return (
    <div>
      <PageHeader title={player ? `${player.username}` : 'Overview'} description="Your form at a glance.">
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>

      <PracticeCta />

      {overview.isPending ? (
        <Loading />
      ) : overview.isError ? (
        <ErrorState error={overview.error} onRetry={overview.refetch} />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {vm.ratings.slice(0, 2).map((r) => (
              <StatTile key={r.timeClass} label={`${titleCase(r.timeClass)} rating`} value={num(r.last)} hint={r.best ? `Best ${num(r.best)}` : undefined} />
            ))}
            <StatTile label="Accuracy" value={pct(vm.accuracy)} hint="Average per game" />
            <StatTile
              label="Score"
              value={pct(vm.scorePct, 0)}
              hint={vm.record.played ? `${vm.record.wins}W ${vm.record.draws}D ${vm.record.losses}L` : undefined}
            />
            {vm.ratings.length < 2 && (
              <StatTile label="Games analysed" value={num(vm.gamesAnalysed)} hint={vm.gamesTotal ? `of ${num(vm.gamesTotal)}` : undefined} />
            )}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            <Panel title="Rating trend">
              {vm.ratingTrend.length ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={vm.ratingTrend} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                      <CartesianGrid {...gridProps} />
                      <XAxis dataKey="date" {...axisProps} minTickGap={24} />
                      <YAxis {...axisProps} domain={['dataMin - 25', 'dataMax + 25']} width={48} />
                      <Tooltip content={<ChartTooltip />} />
                      {vm.ratingSeries.length > 1 && <Legend itemSorter={null} wrapperStyle={{ fontSize: 12, color: 'var(--text-secondary)' }} />}
                      {vm.ratingSeries.map((s) => (
                        <Line isAnimationActive={false} key={s} type="monotone" dataKey={s} name={titleCase(s)} stroke={seriesColor(s)} strokeWidth={2} dot={false} connectNulls />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty title={filling ? "Building your rating history…" : "No rating history yet"}>{filling}</Empty>
              )}
            </Panel>

            <Panel title="Accuracy trend">
              {vm.accuracyTrend.length ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={vm.accuracyTrend} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                      <CartesianGrid {...gridProps} />
                      <XAxis dataKey="period" {...axisProps} minTickGap={24} />
                      <YAxis {...axisProps} domain={['dataMin - 3', 'dataMax + 3']} width={48} tickFormatter={(v) => Math.round(v)} />
                      <Tooltip content={<ChartTooltip format={(v) => pct(v)} />} />
                      <Line isAnimationActive={false} type="monotone" dataKey="accuracy" name="Accuracy" stroke="var(--chart-1)" strokeWidth={2} dot={{ r: 3, fill: 'var(--chart-1)', stroke: 'var(--bg-card)', strokeWidth: 2 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty title={filling ? "Measuring your accuracy…" : "No accuracy history yet"}>{filling}</Empty>
              )}
            </Panel>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-4">
            <Panel title="Skill areas" subtitle={vm.skills.some((s) => s.isPercentile) ? 'Percentile vs players at your rating' : 'Score out of 100'}>
              {vm.skills.length >= 3 ? (
                <>
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <RadarChart data={vm.skills} outerRadius="62%">
                        <PolarGrid stroke="var(--chart-grid)" />
                        <PolarAngleAxis dataKey="label" tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                        <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                        <Tooltip content={<ChartTooltip format={(v) => Math.round(v)} />} />
                        <Radar isAnimationActive={false} dataKey="score" name="Score" stroke="var(--chart-1)" fill="var(--chart-1)" fillOpacity={0.3} strokeWidth={2} />
                      </RadarChart>
                    </ResponsiveContainer>
                  </div>
                  <ul className="sr-only">
                    {vm.skills.map((s) => (
                      <li key={s.key}>
                        {s.label}: {Math.round(s.score)}
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <Empty title="Skill areas need more analysed games">{filling}</Empty>
              )}
            </Panel>

            <Panel
              title="Your biggest leaks"
              actions={
                <Link to="/plan" className="text-xs text-accent inline-flex items-center gap-1">
                  Weekly plan <ArrowRight className="w-3 h-3" aria-hidden="true" />
                </Link>
              }
            >
              {weaknesses.isPending ? (
                <Loading />
              ) : top.length ? (
                <div className="space-y-3">
                  {top.map((w, i) => (
                    <WeaknessCard key={w.id} weakness={w} rank={i + 1} />
                  ))}
                </div>
              ) : (
                <Empty title="No clear weaknesses yet">We need a few more analysed games to rank them with confidence.</Empty>
              )}
            </Panel>
          </div>
        </div>
      )}
    </div>
  )
}

function PracticeCta() {
  const { data } = usePracticeStats()
  if (!data) return null
  const due = (data.due_now ?? 0) + (data.new_available ?? 0)
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 surface-card px-4 py-3 mb-4">
      <div className="flex items-center gap-3">
        <span className="w-9 h-9 rounded-md bg-track flex items-center justify-center">
          <Puzzle className="w-5 h-5 text-accent" aria-hidden="true" />
        </span>
        <div>
          <p className="text-sm font-medium text-fg">
            {due ? `Today's practice: ${data.due_now ?? 0} due, ${data.new_available ?? 0} new` : 'All caught up for today'}
          </p>
          <p className="text-xs text-fg3 flex items-center gap-2">
            <span>{data.reviewed_today ?? 0} reviewed today</span>
            {data.streak_days ? (
              <span className="inline-flex items-center gap-1">
                <Flame className="w-3 h-3 text-[var(--chart-2)]" aria-hidden="true" /> {data.streak_days}-day streak
              </span>
            ) : null}
          </p>
        </div>
      </div>
      <Link to="/practice" className={`btn ${due ? 'btn-accent' : ''}`}>
        {due ? 'Start practice' : 'Practise anyway'}
      </Link>
    </div>
  )
}
