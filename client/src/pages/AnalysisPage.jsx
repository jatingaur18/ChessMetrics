import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, ClipboardCopy, RotateCcw, Undo2 } from 'lucide-react'
import { START_FEN, uciToMove } from '../lib/chess.js'
import { useEngineAnalysis } from '../lib/engine.js'
import { extendLine, lineToPgn, normaliseFen, parseGameText, plyOf } from '../lib/line.js'
import Board from '../components/chess/Board.jsx'
import MoveList from '../components/chess/MoveList.jsx'
import EvalBar from '../components/analysis/EvalBar.jsx'
import EnginePanel from '../components/analysis/EnginePanel.jsx'
import NavControls from '../components/analysis/NavControls.jsx'
import useNavKeys from '../components/analysis/useNavKeys.js'
import useMoveInput from '../components/analysis/useMoveInput.js'
import { useEnginePrefs } from '../components/analysis/prefs.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'

const ENGINE_ARROW = 'rgba(59, 130, 246, 0.75)'

/** Free analysis board: play any moves, load a FEN or PGN, live in-browser Stockfish. */
export default function AnalysisPage() {
  const [sp, setSp] = useSearchParams()
  const initial = normaliseFen(sp.get('fen') || '') || START_FEN
  const [line, setLine] = useState({ start: initial, moves: [], cursor: 0 })
  const [flipped, setFlipped] = useState(() => initial.split(' ')[1] === 'b')
  const prefs = useEnginePrefs()

  const fen = line.cursor ? line.moves[line.cursor - 1].fen : line.start
  const engine = useEngineAnalysis(fen, { enabled: prefs.enabled, multipv: prefs.multipv })

  const play = (uci) => {
    const r = extendLine(line.start, line.moves, line.cursor, uci)
    if (r) setLine({ ...line, ...r })
    return !!r
  }
  const playMany = (ucis) => {
    let l = line
    for (const u of ucis) {
      const r = extendLine(l.start, l.moves, l.cursor, u)
      if (!r) break
      l = { ...l, ...r }
    }
    setLine(l)
  }
  const setCursor = (c) => setLine({ ...line, cursor: Math.max(0, Math.min(line.moves.length, c)) })
  const load = (start, moves = [], cursor = moves.length) => {
    setLine({ start, moves, cursor })
    setFlipped(start.split(' ')[1] === 'b' && moves.length === 0)
    setSp(start === START_FEN ? {} : { fen: start }, { replace: true })
  }

  const nav = {
    onFirst: () => setCursor(0),
    onPrev: () => setCursor(line.cursor - 1),
    onNext: () => setCursor(line.cursor + 1),
    onLast: () => setCursor(line.moves.length),
  }
  useNavKeys({ ...nav, onFlip: () => setFlipped((f) => !f) })
  const input = useMoveInput(fen, play)

  const orientation = flipped ? 'black' : 'white'
  const lastNode = line.cursor ? line.moves[line.cursor - 1] : null
  const top = engine.lines[0]
  const arrows = top?.pv?.[0] && top.depth >= 8 ? [{ ...uciToMove(top.pv[0]), color: ENGINE_ARROW }] : []
  const barScore = engine.status === 'over' ? engine.over.score : top && top.depth >= 6 ? top.score : null

  const firstPly = plyOf(line.start)
  const listMoves = useMemo(
    () => line.moves.map((m, i) => ({ ply: firstPly + i, color: m.color, san: m.san })),
    [line.moves, firstPly],
  )

  return (
    <div>
      <PageHeader title="Analysis board" description="Set up any position or paste a game, then explore it with Stockfish running in your browser." live={false} />

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,600px)_minmax(0,1fr)] gap-4 lg:gap-6">
        <div className="space-y-2.5 min-w-0">
          <div className="flex gap-2">
            <EvalBar score={barScore} orientation={orientation} source={top ? `live, depth ${top.depth}` : null} />
            <div className="flex-1 min-w-0">
              <Board id="analysis" fen={fen} orientation={orientation} lastMove={lastNode} arrows={arrows} label="Analysis board" {...input} />
            </div>
          </div>
          <NavControls
            {...nav}
            onFlip={() => setFlipped((f) => !f)}
            flipped={flipped}
            atStart={line.cursor === 0}
            atEnd={line.cursor === line.moves.length}
          >
            <button type="button" className="btn btn-icon" onClick={() => setLine({ ...line, moves: line.moves.slice(0, Math.max(0, line.cursor - 1)), cursor: Math.max(0, line.cursor - 1) })} disabled={line.cursor === 0} aria-label="Take back move">
              <Undo2 className="w-4 h-4" aria-hidden="true" />
            </button>
            <button type="button" className="btn btn-icon" onClick={() => load(START_FEN)} aria-label="Reset to the starting position">
              <RotateCcw className="w-4 h-4" aria-hidden="true" />
            </button>
          </NavControls>
        </div>

        <div className="space-y-3 min-w-0">
          <EnginePanel
            fen={fen}
            analysis={engine}
            enabled={prefs.enabled}
            onToggle={prefs.setEnabled}
            multipv={prefs.multipv}
            onMultipv={prefs.setMultipv}
            onPlay={playMany}
          />

          <Panel title="Moves" bodyClassName="p-2">
            {listMoves.length ? (
              <MoveList moves={listMoves} current={firstPly + line.cursor - 1} onSelect={(p) => setCursor(p - firstPly + 1)} className="max-h-64" />
            ) : (
              <p className="text-xs text-fg3 px-2 py-2">Drag or click pieces to play moves. Click an engine move to play its line.</p>
            )}
          </Panel>

          <PositionTools fen={fen} start={line.start} moves={line.moves} onLoad={load} />
        </div>
      </div>
    </div>
  )
}

function PositionTools({ fen, start, moves, onLoad }) {
  const [fenText, setFenText] = useState(null)
  const [pgnText, setPgnText] = useState('')
  const [error, setError] = useState(null)
  const [copied, setCopied] = useState(null)

  const copy = async (what, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(what)
      setTimeout(() => setCopied(null), 1500)
    } catch {
      setError('Clipboard unavailable - select the text and copy it manually.')
    }
  }

  const loadFen = (e) => {
    e.preventDefault()
    const f = normaliseFen(fenText ?? fen)
    if (!f) return setError('That FEN is not a legal position.')
    setError(null)
    setFenText(null)
    onLoad(f)
  }
  const loadPgn = (e) => {
    e.preventDefault()
    try {
      const g = parseGameText(pgnText)
      setError(null)
      onLoad(g.start, g.moves, 0)
    } catch {
      setError('Could not read that PGN.')
    }
  }

  return (
    <Panel title="Position">
      <form onSubmit={loadFen} className="space-y-1.5">
        <label htmlFor="fen-input" className="text-xs font-medium text-fg2">FEN</label>
        <div className="flex gap-2">
          <input
            id="fen-input"
            className="input flex-1 min-w-0 font-mono text-xs"
            value={fenText ?? fen}
            onChange={(e) => setFenText(e.target.value)}
            spellCheck={false}
          />
          <button type="submit" className="btn text-xs">Load</button>
          <button type="button" className="btn btn-icon" onClick={() => copy('fen', fen)} aria-label="Copy FEN">
            {copied === 'fen' ? <Check className="w-4 h-4" aria-hidden="true" /> : <ClipboardCopy className="w-4 h-4" aria-hidden="true" />}
          </button>
        </div>
      </form>
      <form onSubmit={loadPgn} className="space-y-1.5 mt-4">
        <label htmlFor="pgn-input" className="text-xs font-medium text-fg2">Paste a PGN</label>
        <textarea
          id="pgn-input"
          className="input w-full h-24 font-mono text-xs py-2"
          value={pgnText}
          onChange={(e) => setPgnText(e.target.value)}
          placeholder="1. e4 e5 2. Nf3 Nc6 3. Bb5 …"
          spellCheck={false}
        />
        <div className="flex gap-2">
          <button type="submit" className="btn text-xs" disabled={!pgnText.trim()}>Load PGN</button>
          {moves.length > 0 && (
            <button type="button" className="btn text-xs" onClick={() => copy('pgn', lineToPgn(start, moves))}>
              {copied === 'pgn' ? 'Copied' : 'Copy line as PGN'}
            </button>
          )}
        </div>
      </form>
      {error && <p role="alert" className="text-sm text-loss mt-2">{error}</p>}
    </Panel>
  )
}
