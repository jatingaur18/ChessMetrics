/** Accessible segmented control (radio group). options: [{value, label}] */
export default function Segmented({ value, onChange, options, label, size = 'sm' }) {
  const pad = size === 'sm' ? 'h-7 px-2.5 text-xs' : 'h-8 px-3 text-sm'
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-0.5 rounded-lg border border-line bg-inset p-0.5">
      {options.map((o) => {
        const active = o.value === value
        const cls = active ? 'bg-card text-fg shadow-[0_1px_2px_rgb(0_0_0/0.08)]' : 'text-fg3 hover:text-fg'
        return (
          <button
            key={String(o.value)}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(o.value)}
            className={`${pad} rounded-md font-medium transition-colors ${cls}`}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
