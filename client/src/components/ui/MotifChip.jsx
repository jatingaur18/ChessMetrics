import { titleCase } from '../../lib/format.js'

export default function MotifChip({ motif, active, onClick }) {
  const tone = active ? 'border-accent text-fg bg-track' : 'border-line text-fg2 bg-inset'
  const cls = `inline-flex items-center rounded-full border px-2 py-0.5 text-[0.7rem] font-medium ${tone}`
  if (onClick) {
    return (
      <button type="button" className={cls} onClick={onClick} aria-pressed={!!active}>
        {titleCase(motif)}
      </button>
    )
  }
  return <span className={cls}>{titleCase(motif)}</span>
}
