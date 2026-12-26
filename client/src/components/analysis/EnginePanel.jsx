import { Cpu, LoaderCircle } from 'lucide-react'
import { ENGINE_NAME, formatScore } from '../../lib/engine.js'
import { moveNumber, plyOf, pvNodes } from '../../lib/line.js'
import Segmented from '../ui/Segmented.jsx'

const LINE_OPTIONS = [1, 2, 3].map((n) => ({ value: n, label: String(n) }))

/**
 * Live engine output for the current position.
 * analysis: result of useEngineAnalysis. onPlay(ucis) plays a PV prefix on the board.
 */
export default function EnginePanel({ fen, analysis, enabled, onToggle, multipv, onMultipv, onPlay }) {
  const { status, lines, depth, nps, over, error } = analysis
  const startPly = plyOf(fen)

  return (
    <section className="surface-card overflow-hidden" aria-label="Live engine analysis">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2 border-b border-line">
        <label className="inline-flex items-center gap-2 cursor-pointer select-none">
          <input type="checkbox" className="peer sr-only" checked={enabled} onChange={(e) => onToggle(e.target.checked)} />
          <span className="relative w-8 h-[1.125rem] rounded-full bg-line-strong transition-colors peer-checked:bg-accent peer-focus-visible:ring-2 peer-focus-visible:ring-accent after:absolute after:top-0.5 after:left-0.5 after:w-3.5 after:h-3.5 after:rounded-full after:bg-white after:transition-transform peer-checked:after:translate-x-3.5" />
          <span className="text-sm font-medium text-fg inline-flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-fg3" aria-hidden="true" /> {ENGINE_NAME}
          </span>
        </label>
        <span className="ml-auto flex items-center gap-2 text-xs text-fg3 num" aria-live="off">
          {status === 'thinking' || status === 'loading' ? <LoaderCircle className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> : null}
          {enabled && depth > 0 && <span>depth {depth}</span>}
          {enabled && nps > 0 && <span className="hidden sm:inline">· {Math.round(nps / 1000)} kN/s</span>}
        </span>
        {enabled && onMultipv && (
          <div className="shrink-0">
            <Segmented label="Engine lines" value={multipv} onChange={onMultipv} options={LINE_OPTIONS} />
          </div>
        )}
      </header>

      <div className="px-1.5 py-1.5 min-h-[2.75rem]">
        {!enabled ? (
          <p className="px-1.5 py-1.5 text-xs text-fg3">Engine off. Runs in your browser; nothing is sent to the server.</p>
        ) : status === 'error' ? (
          <p className="px-1.5 py-1.5 text-xs text-loss">Engine failed to load: {error}</p>
        ) : status === 'over' ? (
          <p className="px-1.5 py-1.5 text-sm text-fg2">
            {over.kind === 'checkmate' ? `Checkmate - ${over.winner === 'white' ? 'White' : 'Black'} wins` : `Draw by ${over.kind}`}
          </p>
        ) : !lines.length ? (
          <p className="px-1.5 py-1.5 text-xs text-fg3">{status === 'loading' ? 'Starting engine…' : 'Thinking…'}</p>
        ) : (
          <ol className="space-y-0.5">
            {lines.map((l) => (
              <EngineLine key={l.multipv} fen={fen} line={l} startPly={startPly} onPlay={onPlay} />
            ))}
          </ol>
        )}
      </div>
    </section>
  )
}

function EngineLine({ fen, line, startPly, onPlay }) {
  const nodes = pvNodes(fen, line.pv, 14)
  const whiteGood = line.score.mate !== undefined ? line.score.mate > 0 : line.score.cp >= 0
  return (
    <li className="flex items-start gap-2 px-1.5 py-1 rounded-md hover:bg-hover">
      <span
        className={`num shrink-0 w-14 text-center text-xs font-semibold rounded px-1 py-0.5 mt-px ${
          whiteGood ? 'bg-[#f4f4f2] text-[#262421]' : 'bg-[#262421] text-[#f4f4f2]'
        } border border-line`}
      >
        {formatScore(line.score)}
      </span>
      <p className="text-[0.8rem] leading-relaxed text-fg2 min-w-0 line-clamp-2">
        {nodes.map((n, i) => {
          const ply = startPly + i
          const showNum = i === 0 || n.color === 'white'
          return (
            <span key={i}>
              {showNum && <span className="text-fg3 num">{moveNumber(ply)}</span>}
              <button
                type="button"
                className="px-0.5 rounded hover:bg-accent hover:text-accent-fg font-medium"
                onClick={() => onPlay?.(nodes.slice(0, i + 1).map((x) => x.uci))}
                title="Play this line up to here"
              >
                {n.san}
              </button>{' '}
            </span>
          )
        })}
      </p>
    </li>
  )
}
