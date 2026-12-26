// Pure helpers for a line of moves: [{ uci, san, from, to, fen, color }] played from a start FEN.
import { Chess } from 'chess.js'
import { uciToMove } from './chess.js'

/** Play one UCI move from fen. Returns a move node or null if illegal. */
export function playUci(fen, uci) {
  try {
    const g = new Chess(fen)
    const m = g.move(uciToMove(uci))
    if (!m) return null
    return { uci: m.from + m.to + (m.promotion || ''), san: m.san, from: m.from, to: m.to, fen: g.fen(), color: m.color === 'w' ? 'white' : 'black' }
  } catch {
    return null
  }
}

/** Convert a UCI principal variation to nodes (stops at the first illegal move). */
export function pvNodes(fen, ucis, limit = 24) {
  const out = []
  let cur = fen
  for (const u of ucis.slice(0, limit)) {
    const n = playUci(cur, u)
    if (!n) break
    out.push(n)
    cur = n.fen
  }
  return out
}

/** Absolute ply (1 = White's first move) of the move played from `fen`. */
export function plyOf(fen) {
  const parts = (fen || '').split(' ')
  const full = Number(parts[5]) || 1
  return (full - 1) * 2 + (parts[1] === 'b' ? 2 : 1)
}

/** "12." for White, "12…" for Black. */
export function moveNumber(ply) {
  return `${Math.ceil(ply / 2)}${ply % 2 === 0 ? '…' : '.'}`
}

/**
 * Play `uci` at `cursor` in `moves` (cursor = number of moves applied).
 * If it matches the next move the cursor just advances; otherwise the line is cut and extended.
 * Returns { moves, cursor } or null if illegal.
 */
export function extendLine(startFen, moves, cursor, uci) {
  const fen = cursor === 0 ? startFen : moves[cursor - 1].fen
  const next = moves[cursor]
  if (next && next.uci === uci) return { moves, cursor: cursor + 1 }
  const node = playUci(fen, uci)
  if (!node) return null
  return { moves: [...moves.slice(0, cursor), node], cursor: cursor + 1 }
}

/** Parse PGN or a SAN/UCI move list. Returns { start, moves } or throws. */
export function parseGameText(text) {
  const g = new Chess()
  g.loadPgn(text.trim())
  const history = g.history({ verbose: true })
  const start = history[0]?.before ?? g.fen()
  return {
    start,
    moves: history.map((m) => ({
      uci: m.from + m.to + (m.promotion || ''), san: m.san, from: m.from, to: m.to, fen: m.after, color: m.color === 'w' ? 'white' : 'black',
    })),
  }
}

/** Validate a FEN with chess.js. Returns the normalised FEN or null. */
export function normaliseFen(fen) {
  try {
    return new Chess(fen.trim()).fen()
  } catch {
    return null
  }
}

/** Line as PGN movetext from a start FEN (with FEN headers when not the initial position). */
export function lineToPgn(startFen, moves) {
  const g = new Chess(startFen)
  for (const m of moves) g.move(uciToMove(m.uci))
  return g.pgn()
}
