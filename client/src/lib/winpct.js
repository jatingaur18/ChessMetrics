// Win% helpers (Lichess model). All values are 0..100.

export function winFromCp(cp) {
  if (cp === null || cp === undefined || Number.isNaN(cp)) return null
  const c = Math.max(-1000, Math.min(1000, cp))
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * c)) - 1)
}

/** White-POV Win% after a move row from game_moves. */
export function whiteWinAfter(row) {
  if (!row) return null
  if (typeof row.win_after === 'number') {
    return row.color === 'black' ? 100 - row.win_after : row.win_after
  }
  if (typeof row.cp_after === 'number') return winFromCp(row.cp_after)
  return null
}

/** White-POV Win% before a move row. */
export function whiteWinBefore(row) {
  if (!row) return null
  if (typeof row.win_before === 'number') {
    return row.color === 'black' ? 100 - row.win_before : row.win_before
  }
  if (typeof row.cp_before === 'number') return winFromCp(row.cp_before)
  return null
}

/** Human readable eval from White-POV centipawns (mates folded as ±(100000-n)). */
export function formatCp(cp) {
  if (cp === null || cp === undefined) return '–'
  if (Math.abs(cp) >= 90000) {
    const n = 100000 - Math.abs(cp)
    return `${cp > 0 ? '' : '-'}M${n}`
  }
  const v = cp / 100
  return `${v > 0 ? '+' : ''}${v.toFixed(1)}`
}
