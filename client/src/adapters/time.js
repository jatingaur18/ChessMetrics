import { PHASES, asArray, entries, numOrNull, pctOrNull, pick } from './util.js'

/**
 * GET /api/stats/time  ->  { bands: [{band, moves, blunderRate, mistakeRate, accuracy}],
 *   timeUse: [{move, avgTime, clockPct}], flag: {losses, wins, lossPct}, byPhase: [{phase, avgTime, share}] }
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { clock_bands: [{band: "<10%", moves, blunders_per_100, mistakes_per_100, accuracy}],
 *   time_use: [{move, avg_move_time, avg_clock_pct}],
 *   flag: {losses_on_time, wins_on_time, loss_on_time_pct},
 *   by_phase: {opening: {avg_move_time, time_share}, ...} }
 */
export function adaptTime(raw) {
  const o = raw ?? {}
  const flag = pick(o, 'flag', 'flagging', 'timeouts') ?? {}
  const byPhase = entries(pick(o, 'by_phase', 'phases'), 'phase')
  return {
    bands: asArray(pick(o, 'clock_bands', 'bands', 'by_clock')).map((b) => ({
      band: String(pick(b, 'band', 'label', 'range') ?? ''),
      moves: numOrNull(pick(b, 'moves', 'n')),
      blunderRate: numOrNull(pick(b, 'blunders_per_100', 'blunder_rate')),
      mistakeRate: numOrNull(pick(b, 'mistakes_per_100', 'mistake_rate')),
      accuracy: numOrNull(pick(b, 'accuracy')),
    })),
    timeUse: asArray(pick(o, 'time_use', 'time_curve', 'by_move'))
      .map((r) => ({
        move: numOrNull(pick(r, 'move', 'move_number', 'ply')),
        avgTime: numOrNull(pick(r, 'avg_move_time', 'avg_time', 'move_time')),
        clockPct: numOrNull(pick(r, 'avg_clock_pct', 'clock_pct')),
      }))
      .filter((r) => r.move != null),
    flag: {
      losses: numOrNull(pick(flag, 'losses_on_time', 'losses')),
      wins: numOrNull(pick(flag, 'wins_on_time', 'wins')),
      lossPct: pctOrNull(pick(flag, 'loss_on_time_pct', 'pct_of_losses', 'loss_pct')),
    },
    byPhase: PHASES.map((phase) => {
      const r = byPhase.find((x) => (x.phase ?? x.key) === phase) ?? {}
      return {
        phase,
        avgTime: numOrNull(pick(r, 'avg_move_time', 'avg_time')),
        share: pctOrNull(pick(r, 'time_share', 'share')),
      }
    }),
  }
}
