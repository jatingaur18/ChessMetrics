import { isSyncBusy, useSyncStatus } from '../../api/hooks.js'
import { usePlayerContext } from '../../state/player.js'
import { num } from '../../lib/format.js'

/** "Live · 23 of 100 analysed" while the active player's games are being processed. */
export default function LiveBadge() {
  const { player } = usePlayerContext()
  const sync = useSyncStatus().data?.players?.find((p) => p.player_id === player?.player_id)
  if (!isSyncBusy(sync)) return null
  const total = Math.max(sync.imported ?? 0, sync.games_total ?? 0)
  return (
    <span
      className="inline-flex items-center gap-2 h-7 px-2.5 rounded-full border border-line bg-card text-xs text-fg2"
      title="Every number on this page updates as more games finish analysis"
    >
      <span className="relative flex w-2 h-2" aria-hidden="true">
        <span className="absolute inline-flex w-full h-full rounded-full bg-accent opacity-60 animate-ping" />
        <span className="relative inline-flex w-2 h-2 rounded-full bg-accent" />
      </span>
      <span>
        Live · <span className="num text-fg">{num(sync.analysed ?? 0)}</span>
        {total ? <> of <span className="num">{num(total)}</span></> : null} analysed
      </span>
    </span>
  )
}
