import { asArray, entries, numOrNull, pctOrNull, pick } from './util.js'
import { TIME_CLASSES } from '../lib/format.js'

export const SKILL_LABELS = {
  opening: 'Opening',
  tactics: 'Tactics',
  middlegame: 'Middlegame',
  endgame: 'Endgame',
  advantage_capitalization: 'Converting',
  resourcefulness: 'Resourcefulness',
  time_management: 'Time',
}

/**
 * GET /api/stats/overview  ->  view model for the Overview page.
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { games_analysed, games_total, accuracy, record: {wins, draws, losses},
 *   rating_history: [{date|period, time_class, rating}]  (or {blitz: [{date, rating}], ...}),
 *   accuracy_trend: [{period, accuracy, games}],
 *   skills: {opening: {score, percentile}, ...} | [{area, score, percentile}] }
 * `me.players[].ratings` is used as a fallback for current ratings.
 */
export function adaptOverview(raw, player) {
  const o = raw ?? {}
  const rec = pick(o, 'record', 'results') ?? {}
  const wins = numOrNull(pick(rec, 'wins', 'win')) ?? 0
  const draws = numOrNull(pick(rec, 'draws', 'draw')) ?? 0
  const losses = numOrNull(pick(rec, 'losses', 'loss')) ?? 0
  const played = wins + draws + losses

  // Rating trend: pivot to [{date, blitz, rapid, ...}]
  const ratingRaw = pick(o, 'rating_history', 'rating_trend', 'ratings_over_time')
  const pivot = new Map()
  const addPoint = (date, tc, rating) => {
    if (!date || rating == null) return
    const row = pivot.get(date) ?? { date }
    row[tc || 'rating'] = Number(rating)
    pivot.set(date, row)
  }
  if (Array.isArray(ratingRaw)) {
    for (const r of ratingRaw) addPoint(pick(r, 'date', 'period', 'month'), pick(r, 'time_class'), pick(r, 'rating', 'value'))
  } else if (ratingRaw && typeof ratingRaw === 'object') {
    for (const [tc, rows] of Object.entries(ratingRaw)) {
      for (const r of asArray(rows)) addPoint(pick(r, 'date', 'period', 'month'), tc, pick(r, 'rating', 'value'))
    }
  }
  const ratingTrend = [...pivot.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)))
  const ratingSeries = [...TIME_CLASSES, 'rating'].filter((tc) => ratingTrend.some((r) => r[tc] != null))

  const accuracyTrend = asArray(pick(o, 'accuracy_trend', 'accuracy_by_period', 'accuracy_history'))
    .map((r) => ({ period: pick(r, 'period', 'month', 'date'), accuracy: numOrNull(pick(r, 'accuracy', 'value')), games: pick(r, 'games', 'n') }))
    .filter((r) => r.period && r.accuracy != null)

  const skills = entries(pick(o, 'skills', 'skill_areas'), 'area')
    .map((s) => {
      const key = pick(s, 'area', 'key', 'name')
      return {
        key,
        label: SKILL_LABELS[key] ?? pick(s, 'label') ?? key,
        score: numOrNull(pick(s, 'percentile', 'score', 'value')),
        isPercentile: s.percentile != null,
      }
    })
    .filter((s) => s.key && s.score != null)

  const ratings = TIME_CLASSES.map((tc) => {
    const fromStats = pick(o, `ratings.${tc}`)
    const fromMe = player?.ratings?.[tc]
    const r = fromStats ?? fromMe
    const val = (x) => numOrNull(x && typeof x === 'object' ? x.rating : x)
    return r ? { timeClass: tc, last: val(pick(r, 'last', 'rating', 'current')), best: val(pick(r, 'best')) } : null
  }).filter((r) => r && r.last != null)

  return {
    gamesAnalysed: numOrNull(pick(o, 'games_analysed', 'analysed')),
    gamesTotal: numOrNull(pick(o, 'games_total', 'games')),
    accuracy: numOrNull(pick(o, 'accuracy.overall', 'accuracy', 'avg_accuracy')),
    record: { wins, draws, losses, played },
    scorePct: played ? ((wins + draws / 2) / played) * 100 : pctOrNull(pick(o, 'score')),
    ratings,
    ratingTrend,
    ratingSeries,
    accuracyTrend,
    skills,
  }
}
