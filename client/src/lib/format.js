export function pct(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '–'
  return `${Number(v).toFixed(digits)}%`
}

/** Rates may come as 0..1 or 0..100; normalise to 0..100. */
export function toPct(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return null
  const n = Number(v)
  return n <= 1 && n >= 0 ? n * 100 : n
}

export function num(v, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '–'
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits })
}

export function fmtDate(iso, opts = { month: 'short', day: 'numeric', year: 'numeric' }) {
  if (!iso) return '–'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '–' : d.toLocaleDateString(undefined, opts)
}

export function titleCase(s) {
  if (!s) return ''
  return String(s)
    .replace(/[_-]+/g, ' ')
    .replace(/([a-z])([A-Z0-9])/g, '$1 $2')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export function fmtSeconds(s) {
  if (s === null || s === undefined) return '–'
  const n = Math.max(0, Math.round(Number(s)))
  if (n < 60) return `${n}s`
  const m = Math.floor(n / 60)
  const r = n % 60
  if (m < 60) return `${m}m ${r}s`
  return `${Math.floor(m / 60)}h ${m % 60}m`
}

export const TIME_CLASSES = ['bullet', 'blitz', 'rapid', 'daily']

export function resultClass(result) {
  if (result === 'win') return 'status-win'
  if (result === 'loss') return 'status-loss'
  return 'status-draw'
}

/** Game route for a game_id (contains a colon, so always encoded). */
export function gameHref(gameId, ply) {
  const base = `/games/${encodeURIComponent(gameId)}`
  return ply !== undefined && ply !== null ? `${base}?ply=${ply}` : base
}
