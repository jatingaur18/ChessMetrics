import { asArray, entries, exampleGame, numOrNull, pctOrNull, pick } from './util.js'

/**
 * GET /api/stats/endgames  ->  { overall: {games, accuracy, conversion, save},
 *   types: [{type, games, accuracy, conversion, conversionN, save, saveN, score}], blown: [example] }
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { overall: {games, accuracy, conversion_rate, save_rate},
 *   by_type: [{type, games, accuracy, conversion_rate, conversion_n, save_rate, save_n, score}] | {type: {...}},
 *   blown_wins: [{game_id, ply, opponent, end_time, type}] }
 */
export function adaptEndgames(raw) {
  const o = raw ?? {}
  const ov = pick(o, 'overall', 'summary') ?? {}
  const types = entries(pick(o, 'by_type', 'types'), 'type')
    .map((r) => ({
      type: pick(r, 'type', 'key', 'name'),
      games: numOrNull(pick(r, 'games', 'n')),
      accuracy: numOrNull(pick(r, 'accuracy')),
      conversion: pctOrNull(pick(r, 'conversion_rate', 'conversion')),
      conversionN: numOrNull(pick(r, 'conversion_n', 'winning_positions')),
      save: pctOrNull(pick(r, 'save_rate', 'save')),
      saveN: numOrNull(pick(r, 'save_n', 'losing_positions')),
      score: pctOrNull(pick(r, 'score')),
    }))
    .filter((t) => t.type)
    .sort((a, b) => (b.games ?? 0) - (a.games ?? 0))

  return {
    overall: {
      games: numOrNull(pick(ov, 'games')),
      accuracy: numOrNull(pick(ov, 'accuracy')),
      conversion: pctOrNull(pick(ov, 'conversion_rate', 'conversion')),
      save: pctOrNull(pick(ov, 'save_rate', 'save')),
    },
    types,
    blown: asArray(pick(o, 'blown_wins', 'blown', 'examples'))
      .map((x) => {
        const g = exampleGame(x)
        return g ? { ...g, type: pick(x, 'type', 'endgame_type') } : null
      })
      .filter(Boolean),
  }
}
