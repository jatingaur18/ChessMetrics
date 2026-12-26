import { useState } from 'react'
import { History, LoaderCircle } from 'lucide-react'
import { isSyncBusy, useStartSync, useSyncStatus } from '../api/hooks.js'
import { usePlayerContext } from '../state/player.js'
import { HISTORY_OPTIONS, estimateLabel } from '../lib/history.js'
import { num } from '../lib/format.js'

/**
 * "How many of your recent games should we analyse?" Radio chips + an estimate.
 * Controlled: value / onChange. `min` hides options at or below it (for "analyse more").
 */
export function HistoryOptions({ value, onChange, min = 0, workers = 1, idPrefix = 'history' }) {
  const options = HISTORY_OPTIONS.filter((n) => n > min)
  return (
    <div>
      <div role="radiogroup" aria-labelledby={`${idPrefix}-label`} className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
        {options.map((n) => {
          const active = n === value
          return (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => onChange(n)}
              className={`num h-9 rounded-lg border text-sm transition-colors ${
                active ? 'border-accent bg-accent-soft text-fg font-medium' : 'border-line text-fg2 hover:border-line-strong hover:text-fg'
              }`}
            >
              {num(n)}
            </button>
          )
        })}
      </div>
      {value ? (
        <p className="mt-2 text-xs text-fg3">
          Full analysis takes {estimateLabel(value, workers)}
          {workers > 1 ? ` with ${workers} analysis workers` : ' on one analysis worker'}. Your newest games go first, and every
          stat updates live as games finish.
        </p>
      ) : null}
    </div>
  )
}

/**
 * In-app control: shows how many recent games this account analyses and lets the
 * user raise it (imports and analyses the older games), or choose for the first time.
 */
export default function AnalyseMore({ compact = false }) {
  const { player } = usePlayerContext()
  const sync = useSyncStatus().data?.players?.find((p) => p.player_id === player?.player_id)
  const start = useStartSync()
  const [open, setOpen] = useState(false)
  const current = sync?.max_games_chosen ? sync.max_games : null
  const [value, setValue] = useState(null)
  if (!sync || player?.platform === 'lichess') return null

  const busy = isSyncBusy(sync)
  const chosen = value ?? HISTORY_OPTIONS.find((n) => n > (current ?? 0)) ?? null
  const canRaise = HISTORY_OPTIONS.some((n) => n > (current ?? 0))

  const submit = () =>
    chosen && start.mutate(chosen, { onSuccess: () => { setOpen(false); setValue(null) } })

  if (!open) {
    return (
      <div className={`flex items-center gap-2 ${compact ? '' : 'text-sm'}`}>
        <span className="text-xs text-fg3 inline-flex items-center gap-1.5">
          <History className="w-3.5 h-3.5" aria-hidden="true" />
          {current ? <>Last <span className="num text-fg2">{num(current)}</span> games</> : 'All recent games'}
        </span>
        {canRaise && (
          <button type="button" className="btn !h-7 text-xs" onClick={() => setOpen(true)}>
            {current ? 'Analyse more' : 'Choose'}
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="surface-card p-4 w-full max-w-xl" role="group" aria-labelledby="more-label">
      <p id="more-label" className="text-sm font-medium text-fg">
        {current ? `Analyse more than your last ${num(current)} games` : 'How many of your recent games should we analyse?'}
      </p>
      <p className="text-xs text-fg3 mt-0.5 mb-3">Older games are imported from Chess.com and join the queue after your current ones.</p>
      <HistoryOptions
        idPrefix="more"
        value={chosen}
        onChange={setValue}
        min={current ?? 0}
        workers={Math.max(1, sync.workers_active ?? 1)}
      />
      {start.isError && <p role="alert" className="mt-2 text-sm text-loss">{start.error.message}</p>}
      <div className="flex gap-2 mt-3">
        <button type="button" className="btn btn-accent" onClick={submit} disabled={!chosen || start.isPending}>
          {start.isPending ? <LoaderCircle className="w-4 h-4 animate-spin" aria-hidden="true" /> : null}
          Analyse {chosen ? num(chosen) : ''} games
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => { setOpen(false); setValue(null) }}>
          Cancel
        </button>
      </div>
      {busy && <p className="mt-2 text-xs text-fg3">An import is running now; the extra games are added as soon as it finishes.</p>}
    </div>
  )
}

