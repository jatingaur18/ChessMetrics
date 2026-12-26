import { asArray, exampleGame, numOrNull, pctOrNull, pick } from './util.js'

/**
 * GET /api/stats/openings?color=&level=family  and  ...&level=variation
 *   ->  [{ key, name, eco, games, wins, draws, losses, score, accuracy,
 *          evalOutOfBook, mistakes, examples, variations: [...] }]
 *
 * Assumed row shape (ALIGN WITH backend/stats once it lands):
 * { family, variation?, eco?, games, wins, draws, losses, score (0..1|%), accuracy,
 *   eval_out_of_book (cp, player POV), mistakes_per_game | mistakes,
 *   example_games: [game_id | {game_id, ...}] }
 * Rows may be at top level (array) or under `items` / `rows` / `lines` / `families`.
 */
export function adaptOpenings(familyRaw, variationRaw) {
  const mapRow = (r) => {
    const wins = numOrNull(pick(r, 'wins', 'record.wins'))
    const draws = numOrNull(pick(r, 'draws', 'record.draws'))
    const losses = numOrNull(pick(r, 'losses', 'record.losses'))
    const games = numOrNull(pick(r, 'games', 'n', 'count')) ?? (wins ?? 0) + (draws ?? 0) + (losses ?? 0)
    let score = pctOrNull(pick(r, 'score', 'score_pct'))
    if (score == null && games) score = (((wins ?? 0) + (draws ?? 0) / 2) / games) * 100
    const family = pick(r, 'family', 'opening_family', 'name')
    const variation = pick(r, 'variation', 'opening_variation')
    return {
      key: `${family ?? ''}|${variation ?? ''}`,
      family,
      name: variation ?? family ?? 'Unknown opening',
      eco: pick(r, 'eco'),
      games,
      wins,
      draws,
      losses,
      score,
      accuracy: numOrNull(pick(r, 'accuracy', 'avg_accuracy', 'post_book_accuracy')),
      evalOutOfBook: numOrNull(pick(r, 'eval_out_of_book', 'avg_eval_out_of_book', 'eval_at_book_exit', 'eval_at_middlegame')),
      mistakes: numOrNull(pick(r, 'mistakes_per_game', 'mistakes', 'mistake_rate')),
      examples: asArray(pick(r, 'example_games', 'examples', 'games_list')).map(exampleGame).filter(Boolean).slice(0, 5),
      variations: [],
    }
  }

  const families = asArray(familyRaw, 'items', 'rows', 'lines', 'families', 'openings').map(mapRow)
  const variations = asArray(variationRaw, 'items', 'rows', 'lines', 'variations', 'openings').map(mapRow)

  const byFamily = new Map(families.map((f) => [f.family, f]))
  for (const v of variations) {
    const parent = byFamily.get(v.family)
    if (parent) parent.variations.push(v)
  }
  for (const f of families) f.variations.sort((a, b) => (b.games ?? 0) - (a.games ?? 0))
  return families.sort((a, b) => (b.games ?? 0) - (a.games ?? 0))
}
