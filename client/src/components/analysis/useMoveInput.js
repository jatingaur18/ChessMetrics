import { useMemo, useState } from 'react'
import { Chess } from 'chess.js'

const SELECTED = { backgroundColor: 'color-mix(in srgb, var(--accent) 45%, transparent)' }
const TARGET = { backgroundImage: 'radial-gradient(circle, rgb(0 0 0 / 0.22) 24%, transparent 26%)' }
const CAPTURE = { backgroundImage: 'radial-gradient(circle, transparent 58%, rgb(0 0 0 / 0.22) 60%)' }

/**
 * Drag-and-drop plus click-to-move for a board. `onMove(uci)` returns true if accepted.
 * Pawns reaching the last rank promote to a queen.
 * Returns props to spread onto <Board>: { draggable, onDrop, onSquareClick, squareStyles }.
 */
export default function useMoveInput(fen, onMove, { enabled = true } = {}) {
  const [sel, setSel] = useState(null) // { fen, square }
  const selected = sel && sel.fen === fen ? sel.square : null

  const game = useMemo(() => {
    try {
      return new Chess(fen)
    } catch {
      return null
    }
  }, [fen])

  const legalFrom = (square) => (game ? game.moves({ square, verbose: true }) : [])

  const tryMove = (from, to) => {
    const m = legalFrom(from).find((x) => x.to === to)
    if (!m) return false
    return onMove(from + to + (m.promotion ? 'q' : '')) !== false
  }

  const squareStyles = {}
  if (selected) {
    squareStyles[selected] = SELECTED
    for (const m of legalFrom(selected)) squareStyles[m.to] = m.captured ? CAPTURE : TARGET
  }

  if (!enabled || !game) return { draggable: false, squareStyles: {} }

  const ownPiece = (square) => {
    const p = game.get(square)
    return p && p.color === game.turn()
  }

  return {
    draggable: true,
    squareStyles,
    canDragPiece: ({ square }) => !!square && ownPiece(square),
    onDrop: (from, to) => {
      setSel(null)
      return tryMove(from, to)
    },
    onSquareClick: (square) => {
      if (selected && selected !== square && tryMove(selected, square)) {
        setSel(null)
        return
      }
      setSel(ownPiece(square) && selected !== square ? { fen, square } : null)
    },
  }
}
