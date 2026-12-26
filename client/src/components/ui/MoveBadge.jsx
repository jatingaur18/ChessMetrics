import { LABELS } from '../../lib/labels.js'

/** Compact label badge: coloured rounded square with an icon (own design). */
export default function MoveBadge({ label, size = 'sm', withText = false }) {
  const meta = LABELS[label]
  if (!meta) return null
  const Icon = meta.icon
  const dims = size === 'lg' ? 'h-6 min-w-6 text-xs' : 'h-4 min-w-4 text-[0.6rem]'
  const iconSize = size === 'lg' ? 'w-3.5 h-3.5' : 'w-2.5 h-2.5'
  return (
    <span
      className={`inline-flex items-center justify-center gap-1 rounded ${dims} ${withText ? 'px-1.5' : ''} font-semibold shrink-0`}
      style={{ backgroundColor: meta.bg, color: meta.fg }}
      title={meta.name}
      aria-label={meta.name}
      role="img"
    >
      <Icon className={iconSize} aria-hidden="true" strokeWidth={2.5} />
      {withText && <span>{meta.name}</span>}
    </span>
  )
}
