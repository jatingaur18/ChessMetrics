import { asArray, exampleGame, numOrNull, pctOrNull, pick } from './util.js'
import { drillLink } from './plan.js'
import { titleCase } from '../lib/format.js'

/**
 * GET /api/weaknesses  ->  [{ id, title, description, kind, priority, frequency, avgWinLost,
 *                             sample, confidence, drill: {href, external, label}, examples }]
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { items: [{ id, kind: "motif"|"phase"|"opening"|"endgame"|"time", key, title?, description?,
 *             priority, frequency, avg_win_lost, sample, confidence (0..1 or "low|medium|high"),
 *             drill: {type, motif?, theme?, url?, label?}, examples: [game ref] }] }
 */
export function adaptWeaknesses(raw) {
  return asArray(raw, 'items', 'weaknesses')
    .map((w, i) => {
      const kind = pick(w, 'kind', 'type', 'dimension')
      const key = pick(w, 'key', 'value', 'motif', 'name')
      const conf = pick(w, 'confidence')
      return {
        id: pick(w, 'id', '_id') ?? `${kind}-${key}-${i}`,
        kind,
        key,
        title: pick(w, 'title', 'label') ?? `${titleCase(kind ?? 'Weakness')}: ${titleCase(key ?? '')}`,
        description: pick(w, 'description', 'evidence', 'summary'),
        priority: numOrNull(pick(w, 'priority', 'score')),
        frequency: numOrNull(pick(w, 'frequency', 'per_100_games')),
        avgWinLost: numOrNull(pick(w, 'avg_win_lost', 'avg_loss')),
        sample: numOrNull(pick(w, 'sample', 'n', 'occurrences')),
        confidence: typeof conf === 'string' ? conf : pctOrNull(conf),
        drill: drillLink(pick(w, 'drill') ?? { type: kind === 'motif' ? 'own_puzzles' : undefined, motif: key }),
        examples: asArray(pick(w, 'examples', 'example_games')).map(exampleGame).filter(Boolean).slice(0, 3),
      }
    })
    .sort((a, b) => (b.priority ?? 0) - (a.priority ?? 0))
}
