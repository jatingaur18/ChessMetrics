import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  CircleX,
  Cpu,
  Download,
  LoaderCircle,
  Puzzle,
  RefreshCw,
  X,
} from 'lucide-react'
import { isSyncBusy, useLiveRefresh, useStartSync, useSyncStatus } from '../../api/hooks.js'
import { usePlayerContext } from '../../state/player.js'
import { fmtDate, fmtSeconds, gameHref, num, pct, resultClass, titleCase } from '../../lib/format.js'
import { readStorage, writeStorage } from '../../lib/storage.js'

const TITLES = {
  importing: 'Importing your games from Chess.com',
  analysing: 'Analysing your games',
  finishing: 'Building puzzles and insights',
  error: 'Import ran into a problem',
  done: 'All caught up',
}

/**
 * Live progress of the import → engine analysis → puzzles/insights pipeline,
 * one card per linked account. Polls /api/sync/status every 3 s while busy and
 * refreshes the dashboards whenever more games finish (useLiveRefresh).
 */
export default function SyncBanner() {
  const { data } = useSyncStatus()
  const { players } = usePlayerContext()
  const list = data?.players ?? []
  useLiveRefresh(list)

  return (
    <div className="space-y-3 mb-5" aria-live="polite">
      {list.map((p) => (
        <PlayerProgress
          key={p.player_id}
          p={p}
          name={players.find((x) => x.player_id === p.player_id)?.username ?? p.player_id}
        />
      ))}
    </div>
  )
}

function PlayerProgress({ p, name }) {
  const busy = isSyncBusy(p)
  const [collapsed, setCollapsed] = useState(() => readStorage('cm.syncCollapsed', false))
  // Show a "done" card for a few seconds after a run finishes, then get out of the way.
  const [prevBusy, setPrevBusy] = useState(busy)
  const [showDone, setShowDone] = useState(false)
  if (busy !== prevBusy) {
    setPrevBusy(busy)
    setShowDone(!busy && p.stage === 'done')
  }
  useEffect(() => {
    if (!showDone) return undefined
    const t = setTimeout(() => setShowDone(false), 15000)
    return () => clearTimeout(t)
  }, [showDone])

  if (p.stage === 'error') return <ErrorCard p={p} name={name} />
  if (!busy) {
    return showDone ? <DoneCard p={p} name={name} onClose={() => setShowDone(false)} /> : null
  }

  const total = Math.max(p.imported ?? 0, p.games_total ?? 0)
  const analysed = p.analysed ?? 0
  const share = total ? Math.min(100, (analysed / total) * 100) : 0
  const toggle = () => {
    setCollapsed(!collapsed)
    writeStorage('cm.syncCollapsed', !collapsed)
  }

  return (
    <section className="surface-card" aria-label={`Analysis progress for ${name}`}>
      <header className="flex items-start gap-3 px-4 pt-3.5">
        <LoaderCircle className="w-5 h-5 mt-0.5 text-accent animate-spin shrink-0" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold text-fg leading-tight">
            {TITLES[p.stage] ?? 'Working on your games'}
            <span className="font-normal text-fg3"> · {name}</span>
          </h2>
          <p className="text-sm text-fg2 mt-1">
            {p.stage === 'importing' && !analysed ? (
              <>
                <strong className="text-fg">{num(p.imported)}</strong> games imported so far · analysis starts as soon as
                they arrive
              </>
            ) : (
              <>
                <strong className="text-fg">{num(analysed)}</strong> of {num(total)} games analysed
              </>
            )}
            {p.pending > 0 && (p.stage !== 'importing' || analysed > 0) && <> · {num(p.pending)} to go</>}
            {p.pending > 0 && p.eta_seconds > 0 && p.stage !== 'importing' && <> · about {fmtSeconds(p.eta_seconds)} left</>}
            {p.rate_per_min && <> · {num(p.rate_per_min, 1)} games/min</>}
          </p>
        </div>
        <button
          type="button"
          className="btn !px-2 !py-1"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? 'Show analysis details' : 'Hide analysis details'}
        >
          {collapsed ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
        </button>
      </header>

      <div className="px-4 pt-3 pb-3.5">
        <div
          className="progress-track"
          role="progressbar"
          aria-label={`Games analysed for ${name}`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(share)}
        >
          <div
            className={`progress-bar transition-all duration-700 ${!analysed && p.stage === 'importing' ? 'animate-pulse w-1/4' : ''}`}
            style={analysed || p.stage !== 'importing' ? { width: `${Math.max(share, analysed ? 2 : 0)}%` } : undefined}
          />
        </div>

        {p.worker_missing && <WorkerMissing />}

        {!collapsed && (
          <>
            <Steps p={p} total={total} />
            <div className="grid gap-4 md:grid-cols-2 mt-4">
              <GameList
                title="Now analysing"
                empty={p.stage === 'importing' ? 'Waiting for the import…' : 'Picking the next game…'}
                games={p.current}
                live
              />
              <GameList title="Just finished" empty="Results appear here as games finish." games={p.recent} />
            </div>
            {p.pending > 0 && analysed > 0 && (
              <p className="text-xs text-fg3 mt-3">
                Your most recent games are analysed first. Charts and tables on every page update as more games finish.
              </p>
            )}
          </>
        )}
      </div>
    </section>
  )
}

function Steps({ p, total }) {
  const imp = p.import_progress
  const bg = (p.background?.mining ?? 0) + (p.background?.stats ?? 0)
  const state = (stage) => {
    const order = ['importing', 'analysing', 'finishing', 'done']
    const at = order.indexOf(p.stage)
    const me = order.indexOf(stage)
    return me < at ? 'done' : me === at ? 'active' : 'waiting'
  }
  const steps = [
    {
      key: 'importing',
      icon: Download,
      title: 'Import from Chess.com',
      detail:
        state('importing') === 'active'
          ? imp?.months_total
            ? `Month ${imp.months_done} of ${imp.months_total} · ${num(imp.games ?? p.imported)} games`
            : `${num(p.imported)} games so far`
          : `${num(total)} games`,
    },
    {
      key: 'analysing',
      icon: Cpu,
      title: 'Engine analysis',
      detail: `${num(p.analysed)} / ${num(total)}${p.skipped ? ` · ${num(p.skipped)} skipped` : ''}${p.failed ? ` · ${num(p.failed)} failed` : ''}`,
    },
    {
      key: 'finishing',
      icon: Puzzle,
      title: 'Puzzles & insights',
      detail: bg ? `${num(bg)} task${bg === 1 ? '' : 's'} queued` : state('finishing') === 'done' ? 'Ready' : 'After analysis',
    },
  ]
  return (
    <ol className="grid gap-2 sm:grid-cols-3 mt-4">
      {steps.map((step, i) => {
        const { key, title, detail } = step
        const s = state(key)
        return (
          <li
            key={key}
            className={`flex items-center gap-3 rounded-md border px-3 py-2 ${
              s === 'active' ? 'border-accent bg-inset' : 'border-line'
            }`}
          >
            <span
              className={`grid place-items-center w-7 h-7 rounded-full shrink-0 text-xs font-semibold ${
                s === 'done' ? 'bg-accent text-accent-fg' : s === 'active' ? 'border-2 border-accent text-accent' : 'border border-line text-fg3'
              }`}
              aria-hidden="true"
            >
              {s === 'done' ? <Check className="w-4 h-4" /> : s === 'active' ? <step.icon className="w-3.5 h-3.5" /> : i + 1}
            </span>
            <span className="min-w-0">
              <span className={`block text-sm font-medium ${s === 'waiting' ? 'text-fg3' : 'text-fg'}`}>
                {title}
                <span className="sr-only"> ({s === 'done' ? 'complete' : s === 'active' ? 'in progress' : 'not started'})</span>
              </span>
              <span className="block text-xs text-fg3 truncate">{detail}</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function GameList({ title, games, empty, live = false }) {
  return (
    <div className="min-w-0">
      <h3 className="label-uppercase mb-2">{title}</h3>
      {games?.length ? (
        <ul className="divide-y divide-line border border-line rounded-md">
          {games.map((g) => (
            <li key={g.id}>
              <Link
                to={gameHref(g.id)}
                className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-hover focus-visible:bg-hover"
              >
                {live ? (
                  <span className="relative flex w-2.5 h-2.5 shrink-0" aria-hidden="true">
                    <span className="absolute inline-flex w-full h-full rounded-full bg-accent opacity-60 animate-ping" />
                    <span className="relative inline-flex w-2.5 h-2.5 rounded-full bg-accent" />
                  </span>
                ) : (
                  <span className={`w-10 shrink-0 text-xs font-semibold uppercase ${resultClass(g.result)}`}>{g.result}</span>
                )}
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-fg">
                    vs {g.opponent?.username ?? 'opponent'}
                    {g.opponent?.rating ? <span className="text-fg3"> ({g.opponent.rating})</span> : null}
                  </span>
                  <span className="block truncate text-xs text-fg3">
                    {[titleCase(g.time_class), fmtDate(g.end_time, { month: 'short', day: 'numeric' }), g.opening?.name]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                </span>
                {!live && g.accuracy != null && (
                  <span className="text-xs text-fg2 tabular-nums shrink-0" title="Your accuracy">
                    {pct(g.accuracy)}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg3 border border-dashed border-line rounded-md px-3 py-3">{empty}</p>
      )}
    </div>
  )
}

function WorkerMissing() {
  const cmd = 'python -m backend.workers'
  const [copied, setCopied] = useState(false)
  return (
    <div role="alert" className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-accent bg-inset px-3 py-2 text-sm">
      <AlertTriangle className="w-4 h-4 text-accent shrink-0" aria-hidden="true" />
      <span className="text-fg2 flex-1 min-w-[12rem]">
        Nothing is being processed: no analysis worker is running. Start one on the server:
      </span>
      <code className="px-2 py-0.5 rounded bg-card border border-line text-xs">{cmd}</code>
      <button
        type="button"
        className="btn !py-1 text-xs"
        onClick={() => {
          navigator.clipboard?.writeText(cmd).then(() => setCopied(true), () => {})
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  )
}

function ErrorCard({ p, name }) {
  const retry = useStartSync()
  return (
    <section role="alert" className="surface-card px-4 py-3 flex flex-wrap items-center gap-3">
      <CircleX className="w-5 h-5 text-loss shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-fg">
          {TITLES.error} <span className="font-normal text-fg3">· {name}</span>
        </p>
        <p className="text-sm text-fg3 truncate" title={p.last_error}>
          {p.last_error || 'The Chess.com import failed.'} {num(p.analysed)} games are analysed so far.
        </p>
      </div>
      <button type="button" className="btn" onClick={() => retry.mutate()} disabled={retry.isPending}>
        <RefreshCw className={`w-4 h-4 ${retry.isPending ? 'animate-spin' : ''}`} aria-hidden="true" /> Retry import
      </button>
    </section>
  )
}

function DoneCard({ p, name, onClose }) {
  return (
    <section className="surface-card px-4 py-3 flex items-center gap-3">
      <span className="grid place-items-center w-7 h-7 rounded-full bg-accent text-accent-fg shrink-0" aria-hidden="true">
        <Check className="w-4 h-4" />
      </span>
      <p className="text-sm text-fg2 flex-1">
        <strong className="text-fg">All {num(p.analysed)} games analysed</strong> for {name}. Puzzles from your mistakes and
        your insights are ready.
      </p>
      <Link to="/practice" className="btn btn-accent text-sm">
        Start practice
      </Link>
      <button type="button" className="btn !px-2" onClick={onClose} aria-label="Dismiss">
        <X className="w-4 h-4" />
      </button>
    </section>
  )
}
