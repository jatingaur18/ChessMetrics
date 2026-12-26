import { asArray, entries, numOrNull, pctOrNull, pick } from './util.js'

/**
 * GET /api/stats/tactics  ->  { awareness, luck, missedPer100, allowedPer100,
 *   motifs: [{motif, missed, allowed, total}], examples: [{mistakeId, gameId, ply, fen, motifs, kind, playedSan}] }
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { awareness (0..1|%), luck, missed_per_100, allowed_per_100,
 *   by_motif: [{motif, missed, allowed}] | {fork: {missed, allowed}},
 *   examples: [mistake doc subset: {_id|mistake_id, game_id, ply, fen_before, motifs, kind, played_san}] }
 */
export function adaptTactics(raw) {
  const o = raw ?? {}
  const motifs = entries(pick(o, 'by_motif', 'motifs'), 'motif')
    .map((m) => {
      const missed = numOrNull(pick(m, 'missed', 'missed_tactic')) ?? 0
      const allowed = numOrNull(pick(m, 'allowed', 'allowed_tactic')) ?? 0
      return { motif: pick(m, 'motif', 'key', 'theme'), missed, allowed, total: missed + allowed }
    })
    .filter((m) => m.motif)
    .sort((a, b) => b.total - a.total)

  return {
    awareness: pctOrNull(pick(o, 'awareness', 'punish_rate')),
    luck: pctOrNull(pick(o, 'luck')),
    missedPer100: numOrNull(pick(o, 'missed_per_100', 'missed_rate')),
    allowedPer100: numOrNull(pick(o, 'allowed_per_100', 'allowed_rate')),
    motifs,
    examples: asArray(pick(o, 'examples', 'example_positions')).map((e) => ({
      mistakeId: pick(e, 'mistake_id', '_id', 'id'),
      gameId: pick(e, 'game_id'),
      ply: numOrNull(pick(e, 'ply')),
      fen: pick(e, 'fen_before', 'fen'),
      color: pick(e, 'color'),
      motifs: asArray(pick(e, 'motifs')),
      kind: pick(e, 'kind'),
      playedSan: pick(e, 'played_san'),
      bestUci: pick(e, 'best_uci'),
    })),
  }
}
