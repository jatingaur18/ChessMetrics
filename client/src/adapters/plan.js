import { asArray, numOrNull, pick } from './util.js'
import { titleCase } from '../lib/format.js'

/**
 * Map a drill/task descriptor to a link.
 * - own puzzles     -> /practice?motif=<motif>         (in-app)
 * - themed puzzles  -> https://lichess.org/training/<theme>  (external, new tab)
 * - any explicit http(s) url -> external
 */
export function drillLink(d) {
  if (!d) return null
  const type = pick(d, 'type', 'kind')
  const motif = pick(d, 'motif', 'theme')
  const url = pick(d, 'url', 'href')
  if (type === 'own_puzzles' || type === 'srs' || type === 'own_mistakes') {
    return { href: motif ? `/practice?motif=${encodeURIComponent(motif)}` : '/practice', external: false, label: pick(d, 'label') ?? 'Practise your own positions' }
  }
  if (type === 'themed_puzzles' || type === 'lichess_puzzles') {
    const theme = pick(d, 'theme', 'motif')
    return {
      href: url ?? `https://lichess.org/training/${encodeURIComponent(theme ?? 'mix')}`,
      external: true,
      label: pick(d, 'label') ?? `Lichess ${titleCase(theme ?? 'mixed')} puzzles`,
    }
  }
  if (typeof url === 'string') {
    const external = /^https?:\/\//.test(url)
    return { href: url, external, label: pick(d, 'label', 'title') ?? 'Open drill' }
  }
  if (type === 'opening_line') return { href: '/openings', external: false, label: pick(d, 'label') ?? 'Review the line' }
  if (type === 'review_games' || type === 'blown_games') return { href: '/games', external: false, label: pick(d, 'label') ?? 'Review games' }
  return null
}

/**
 * GET /api/plan  ->  { week, items: [{ id, title, why, tasks: [{id, label, quota, link}] }] }
 *
 * Assumed input (ALIGN WITH backend/stats once it lands):
 * { week: "2026-W40" | week_start: "2026-09-28",
 *   items: [{ weakness_id?, title, why?, tasks: [{type, label, quota, motif?, theme?, url?}] }] }
 */
export function adaptPlan(raw) {
  const o = raw ?? {}
  const items = asArray(o, 'items', 'weeks', 'focus', 'plan').map((it, i) => {
    const id = String(pick(it, 'id', 'weakness_id') ?? i)
    return {
      id,
      title: pick(it, 'title', 'label', 'weakness.title') ?? `Focus ${i + 1}`,
      why: pick(it, 'why', 'description', 'reason'),
      tasks: asArray(pick(it, 'tasks', 'drills')).map((t, j) => ({
        id: `${id}:${pick(t, 'id') ?? j}`,
        label: pick(t, 'label', 'title') ?? titleCase(pick(t, 'type') ?? 'Task'),
        quota: numOrNull(pick(t, 'quota', 'count', 'daily')),
        link: drillLink(t),
      })),
    }
  })
  return { week: String(pick(o, 'week', 'week_start', 'generated_for') ?? 'current'), items }
}
