import { Chessboard } from 'react-chessboard'
import { LABELS } from '../../lib/labels.js'

const LAST_MOVE = { backgroundColor: 'color-mix(in srgb, var(--accent) 38%, transparent)' }

/**
 * Themed wrapper around react-chessboard v5 (single `options` prop).
 * props: fen, orientation, lastMove {from,to}, arrows [{from,to,color}],
 *        squareStyles, onDrop(from, to, piece) => bool, onSquareClick(square, piece),
 *        badge { square, label } (move-label icon in the square's corner),
 *        draggable, id, label
 */
export default function Board({
  fen,
  orientation = 'white',
  lastMove,
  arrows = [],
  squareStyles = {},
  onDrop,
  onSquareClick,
  badge,
  draggable = false,
  canDragPiece,
  id = 'board',
  label = 'Chess board',
  animationMs = 200,
}) {
  const styles = { ...squareStyles }
  if (lastMove?.from) styles[lastMove.from] = { ...LAST_MOVE, ...styles[lastMove.from] }
  if (lastMove?.to) styles[lastMove.to] = { ...LAST_MOVE, ...styles[lastMove.to] }
  const badgeMeta = badge?.square ? LABELS[badge.label] : null

  const options = {
    id,
    position: fen,
    boardOrientation: orientation,
    allowDragging: draggable,
    allowDrawingArrows: true,
    animationDurationInMs: animationMs,
    arrows: arrows
      .filter((a) => a?.from && a?.to)
      .map((a) => ({ startSquare: a.from, endSquare: a.to, color: a.color || 'rgba(16, 185, 129, 0.85)' })),
    squareStyles: styles,
    darkSquareStyle: { backgroundColor: 'var(--board-dark)' },
    lightSquareStyle: { backgroundColor: 'var(--board-light)' },
    boardStyle: { borderRadius: '10px', overflow: 'hidden' },
    canDragPiece,
    onSquareClick: onSquareClick ? ({ square, piece }) => onSquareClick(square, piece?.pieceType ?? null) : undefined,
    onPieceDrop: onDrop
      ? ({ sourceSquare, targetSquare, piece }) => {
          if (!targetSquare || targetSquare === sourceSquare) return false
          return onDrop(sourceSquare, targetSquare, piece?.pieceType)
        }
      : undefined,
    squareRenderer: badgeMeta
      ? ({ square, children }) => {
          if (square !== badge.square) return null
          const Icon = badgeMeta.icon
          return (
            <div style={{ width: '100%', height: '100%', position: 'relative', ...styles[square] }}>
              {children}
              <span
                className="absolute flex items-center justify-center rounded-full shadow-md pointer-events-none"
                style={{
                  top: '3%', right: '3%', width: '38%', height: '38%', maxWidth: 28, maxHeight: 28,
                  backgroundColor: badgeMeta.bg, color: badgeMeta.fg, border: '2px solid var(--bg-card)', zIndex: 5,
                }}
                title={badgeMeta.name}
              >
                <Icon style={{ width: '58%', height: '58%' }} strokeWidth={2.75} aria-hidden="true" />
              </span>
            </div>
          )
        }
      : undefined,
  }

  return (
    <div role="region" aria-label={label} className="w-full aspect-square select-none">
      <Chessboard options={options} />
    </div>
  )
}
