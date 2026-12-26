import { formatScore, scoreWin } from '../../lib/engine.js'

/**
 * Vertical evaluation bar beside the board. `score` is White-POV ({cp} | {mate}).
 * White's share fills from White's side of the board (bottom when orientation is white).
 */
export default function EvalBar({ score, orientation = 'white', source, winner }) {
  const win = winner ? (winner === 'white' ? 100 : 0) : scoreWin(score)
  const white = win === null ? 50 : Math.max(2, Math.min(98, win))
  const whiteBottom = orientation === 'white'
  const text = score ? formatScore(score).replace('+', '') : ''
  const whiteAhead = win === null || win >= 50
  // Label sits at the end of the side that is ahead, like a scoreboard.
  const labelAtBottom = whiteAhead === whiteBottom

  return (
    <div
      className="relative w-5 sm:w-6 shrink-0 self-stretch rounded-md overflow-hidden border border-line"
      style={{ backgroundColor: '#262421' }}
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(white)}
      aria-label={`Evaluation ${text || 'unknown'}${source ? ` (${source})` : ''}`}
      title={source ? `${text} · ${source}` : text}
    >
      <div
        className="absolute inset-x-0 transition-[height] duration-300 ease-out"
        style={{ height: `${white}%`, backgroundColor: '#f4f4f2', [whiteBottom ? 'bottom' : 'top']: 0 }}
      />
      {text && (
        <span
          className={`absolute inset-x-0 text-center text-[0.55rem] sm:text-[0.6rem] font-semibold num leading-none ${
            labelAtBottom ? 'bottom-1.5' : 'top-1.5'
          }`}
          style={{ color: whiteAhead ? '#262421' : '#f4f4f2' }}
        >
          {text}
        </span>
      )}
    </div>
  )
}
