import { useEffect, useRef } from 'react'
import MoveBadge from '../ui/MoveBadge.jsx'
import { titleCase } from '../../lib/format.js'

/**
 * Move list in numbered pairs, with phase separators.
 * moves: [{ply, color, san, label?, phase?}] ; current: ply index (0 = start)
 */
export default function MoveList({ moves, current, onSelect, className = '' }) {
  const ref = useRef(null)

  useEffect(() => {
    const box = ref.current
    const el = box?.querySelector(`[data-ply="${current}"]`)
    if (!box || !el) return
    const top = el.offsetTop // box is `relative`, so this is relative to it
    if (top < box.scrollTop || top > box.scrollTop + box.clientHeight - el.offsetHeight) {
      box.scrollTop = top - box.clientHeight / 2
    }
  }, [current])

  // Build rows: {type:'phase', phase} | {type:'pair', n, white, black}
  const rows = []
  let lastPhase = null
  let pair = null
  for (const m of moves ?? []) {
    if (m.phase && m.phase !== lastPhase) {
      if (pair) rows.push(pair)
      pair = null
      rows.push({ type: 'phase', phase: m.phase, key: `phase-${m.ply}` })
      lastPhase = m.phase
    }
    const n = Math.ceil(m.ply / 2)
    if (m.color === 'white' || !pair || pair.n !== n) {
      if (pair) rows.push(pair)
      pair = { type: 'pair', n, white: null, black: null, key: `pair-${m.ply}` }
    }
    pair[m.color === 'black' ? 'black' : 'white'] = m
  }
  if (pair) rows.push(pair)

  const cell = (m) => {
    if (!m) return <span className="px-2 py-1 text-fg3">…</span>
    const active = m.ply === current
    return (
      <button
        type="button"
        data-ply={m.ply}
        onClick={() => onSelect(m.ply)}
        aria-current={active ? 'step' : undefined}
        aria-label={`Move ${Math.ceil(m.ply / 2)} ${m.color}: ${m.san}${m.label ? `, ${m.label}` : ''}`}
        className={`flex items-center justify-between gap-1 w-full text-left px-2 py-1 rounded text-sm font-medium tabular-nums ${
          active ? 'bg-accent text-accent-fg' : 'text-fg2 hover:bg-hover hover:text-fg'
        }`}
      >
        <span className="truncate">{m.san}</span>
        {m.label && m.label !== 'good' && m.label !== 'excellent' && m.label !== 'best' && <MoveBadge label={m.label} />}
      </button>
    )
  }

  return (
    <div ref={ref} className={`overflow-y-auto relative ${className}`}>
      <ol className="text-sm">
        {rows.map((r) =>
          r.type === 'phase' ? (
            <li key={r.key} className="flex items-center gap-2 px-2 pt-3 pb-1" aria-label={`${r.phase} begins`}>
              <span className="label-uppercase">{titleCase(r.phase)}</span>
              <span className="flex-1 h-px bg-line" />
            </li>
          ) : (
            <li key={r.key} className="grid grid-cols-[2.25rem_1fr_1fr] items-center gap-1">
              <span className="text-xs text-fg3 text-right pr-1 tabular-nums">{r.n}.</span>
              {cell(r.white)}
              {cell(r.black)}
            </li>
          ),
        )}
      </ol>
    </div>
  )
}
