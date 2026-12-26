// "Analyse my last N games" choices. The server clamps to its HISTORY_MAX_GAMES.
export const HISTORY_OPTIONS = [50, 100, 250, 500, 1000, 2000]
export const HISTORY_DEFAULT = 100

// Rough engine time per game on one analysis worker (keep in sync with SECONDS_PER_GAME
// in backend/api/games.py). Newest games are analysed first, so results start much sooner.
const SECONDS_PER_GAME = 20

/** "about 35 min" style estimate for analysing `n` games with `workers` workers. */
export function estimateLabel(n, workers = 1) {
  const s = (n * SECONDS_PER_GAME) / Math.max(1, workers)
  if (s < 90) return 'about a minute'
  const min = Math.round(s / 60)
  if (min < 90) return `about ${min} min`
  const h = s / 3600
  return `about ${h < 10 ? h.toFixed(1).replace(/\.0$/, '') : Math.round(h)} h`
}
