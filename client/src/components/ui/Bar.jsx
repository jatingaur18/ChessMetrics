/** Horizontal meter, value 0..100. */
export default function Bar({ value, color = 'var(--accent)', label }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0))
  return (
    <div
      className="progress-track"
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(v)}
      aria-label={label}
    >
      <div className="progress-bar" style={{ width: `${v}%`, backgroundColor: color }} />
    </div>
  )
}
