export default function StatTile({ label, value, hint, tone }) {
  const toneClass = tone === 'good' ? 'text-win' : tone === 'bad' ? 'text-loss' : 'text-fg'
  return (
    <div className="surface-card px-5 py-4 min-w-0">
      <p className="label-uppercase">{label}</p>
      <p className={`num mt-2 text-[1.75rem] leading-none font-medium ${toneClass}`}>{value ?? '–'}</p>
      {hint && <p className="text-xs text-fg3 mt-2 truncate">{hint}</p>}
    </div>
  )
}
