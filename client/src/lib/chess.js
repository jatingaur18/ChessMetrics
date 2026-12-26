import { Chess } from 'chess.js'

export const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

export function uciToMove(uci) {
  if (!uci || uci.length < 4) return null
  return { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || undefined }
}

export function moveToUci(m) {
  return `${m.from}${m.to}${m.promotion || ''}`
}

/** Apply a UCI move to a FEN. Returns { fen, move } or null if illegal. */
export function applyUci(fen, uci) {
  try {
    const g = new Chess(fen)
    const m = g.move(uciToMove(uci))
    return m ? { fen: g.fen(), move: m } : null
  } catch {
    return null
  }
}

/**
 * Positions for a game. Returns { fens: [startFen, afterPly1, ...], plies: [{san, from, to, color}] }.
 * Uses game_moves rows when present (fen_before + uci), else parses the PGN.
 */
export function buildPositions(moves, pgn) {
  if (moves?.length) {
    const start = moves[0]?.fen_before || START_FEN
    const fens = [start]
    const plies = []
    let fen = start
    for (const row of moves) {
      const r = applyUci(row.fen_before || fen, row.uci)
      if (!r) break
      fen = r.fen
      fens.push(fen)
      plies.push({ san: row.san || r.move.san, from: r.move.from, to: r.move.to, color: row.color, uci: row.uci })
    }
    return { fens, plies }
  }
  if (pgn) {
    try {
      const g = new Chess()
      g.loadPgn(pgn)
      const history = g.history({ verbose: true })
      const fens = [history[0]?.before || START_FEN, ...history.map((m) => m.after)]
      const plies = history.map((m) => ({ san: m.san, from: m.from, to: m.to, color: m.color === 'w' ? 'white' : 'black', uci: m.from + m.to + (m.promotion || '') }))
      return { fens, plies }
    } catch {
      /* fall through */
    }
  }
  return { fens: [START_FEN], plies: [] }
}

export function sideToMove(fen) {
  return fen?.split(' ')[1] === 'b' ? 'black' : 'white'
}
