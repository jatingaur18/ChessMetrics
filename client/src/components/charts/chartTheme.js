// Recharts props that read the theme tokens, so charts follow every palette and mode.
// Series hues are the validated categorical slots in fixed order (see scripts/gen-themes.mjs).
export const SERIES = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)']

export const axisProps = {
  tick: { fill: 'var(--chart-text)', fontSize: 11, fontFamily: 'var(--cm-mono)' },
  stroke: 'var(--chart-axis)',
  tickLine: false,
  axisLine: false,
}

export const gridProps = { stroke: 'var(--chart-grid)', strokeDasharray: '0', vertical: false }

export const PHASE_COLORS = {
  opening: 'var(--chart-1)',
  middlegame: 'var(--chart-2)',
  endgame: 'var(--chart-3)',
}
