/** Themed tooltip for Recharts. `format(value, name, entry)` formats each row. */
export default function ChartTooltip({ active, payload, label, format, labelFormat }) {
  if (!active || !payload?.length) return null
  return (
    <div className="surface-card px-3 py-2 text-xs shadow-[0_8px_24px_-12px_rgb(0_0_0/0.35)] min-w-32">
      {label !== undefined && label !== null && (
        <p className="text-fg3 mb-1.5">{labelFormat ? labelFormat(label, payload) : label}</p>
      )}
      {payload.map((p) => (
        <p key={p.dataKey ?? p.name} className="flex items-center gap-2 text-fg leading-5">
          <span className="inline-block w-2 h-2 rounded-full" style={{ backgroundColor: p.color || p.stroke || p.fill }} />
          <span className="text-fg2">{p.name}</span>
          <span className="num font-medium ml-auto pl-3">{format ? format(p.value, p.name, p) : p.value}</span>
        </p>
      ))}
    </div>
  )
}
