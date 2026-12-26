import { PHASES, asArray, entries, numOrNull, pctOrNull, pick } from './util.js'

/**
 * GET /api/stats/phases  ->  { phases: [{phase, accuracy, reached, reachedPct, blunderRate, mistakeRate}],
 *                              trend: [{period, opening, middlegame, endgame}] }
 *
 * Assumed input (ALIGN WITH backend/stats once it lands): either
 *   { by_phase: {opening: {accuracy, games_reached, blunders_per_100, mistakes_per_100}, ...},
 *     trend: [{period, opening, middlegame, endgame}], games }
 * or { accuracy: {opening, ...}, reached: {opening, ...}, ... }.
 */
export function adaptPhases(raw) {
  const o = raw ?? {}
  const byPhase = entries(pick(o, 'by_phase', 'phases'), 'phase')
  const games = numOrNull(pick(o, 'games', 'games_analysed'))

  const phases = PHASES.map((phase) => {
    const row = byPhase.find((r) => (r.phase ?? r.key) === phase) ?? {}
    const reached = numOrNull(pick(row, 'games_reached', 'reached', 'games') ?? pick(o, `reached.${phase}`))
    return {
      phase,
      accuracy: numOrNull(pick(row, 'accuracy') ?? pick(o, `accuracy.${phase}`)),
      reached,
      reachedPct: pctOrNull(pick(row, 'reached_pct')) ?? (games && reached != null ? (reached / games) * 100 : null),
      blunderRate: numOrNull(pick(row, 'blunders_per_100', 'blunder_rate') ?? pick(o, `blunder_rate.${phase}`)),
      mistakeRate: numOrNull(pick(row, 'mistakes_per_100', 'mistake_rate') ?? pick(o, `mistake_rate.${phase}`)),
    }
  })

  const trend = asArray(pick(o, 'trend', 'by_period', 'accuracy_trend'))
    .map((r) => ({
      period: pick(r, 'period', 'month', 'date'),
      opening: numOrNull(pick(r, 'opening', 'accuracy.opening')),
      middlegame: numOrNull(pick(r, 'middlegame', 'accuracy.middlegame')),
      endgame: numOrNull(pick(r, 'endgame', 'accuracy.endgame')),
    }))
    .filter((r) => r.period)

  return { games, phases, trend }
}
