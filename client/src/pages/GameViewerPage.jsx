import { useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, CornerUpLeft, ExternalLink, Lightbulb, Microscope } from 'lucide-react'
import { useGame } from '../api/hooks.js'
import { buildPositions, uciToMove } from '../lib/chess.js'
import { formatScore, scoreFromCp, useEngineAnalysis } from '../lib/engine.js'
import { extendLine, moveNumber, playUci } from '../lib/line.js'
import { BAD_LABELS, LABELS, LABEL_ORDER } from '../lib/labels.js'
import { fmtDate, fmtSeconds, pct, resultClass, titleCase } from '../lib/format.js'
import Board from '../components/chess/Board.jsx'
import EvalGraph from '../components/chess/EvalGraph.jsx'
import MoveList from '../components/chess/MoveList.jsx'
import EvalBar from '../components/analysis/EvalBar.jsx'
import EnginePanel from '../components/analysis/EnginePanel.jsx'
import NavControls from '../components/analysis/NavControls.jsx'
import useNavKeys from '../components/analysis/useNavKeys.js'
import useMoveInput from '../components/analysis/useMoveInput.js'
import { useEnginePrefs } from '../components/analysis/prefs.js'
import MoveBadge from '../components/ui/MoveBadge.jsx'
import Panel from '../components/ui/Panel.jsx'
import Segmented from '../components/ui/Segmented.jsx'
import { ErrorState, Loading } from '../components/ui/States.jsx'

const BEST_ARROW = 'rgba(16, 185, 129, 0.85)'
const ENGINE_ARROW = 'rgba(59, 130, 246, 0.75)'

export default function GameViewerPage() {
  const { id } = useParams()
  const q = useGame(id)

  if (q.isPending) return <Loading label="Loading game…" />
  if (q.isError) return <ErrorState error={q.error} onRetry={q.refetch} />
  return <GameViewer key={id} data={q.data} />
}

/**
 * Navigation state: `index` is the game ply on the board (0 = start). A `variation`
 * is a side line the user explores from game ply `base`: { base, moves, cursor }.
 */
function stepNav(nav, uci, fens, plies) {
  const { index, variation } = nav
  if (!variation) {
    if (plies[index]?.uci === uci) return { index: index + 1, variation: null }
    const node = playUci(fens[index], uci)
    return node ? { index, variation: { base: index, moves: [node], cursor: 1 } } : null
  }
  const r = extendLine(fens[variation.base], variation.moves, variation.cursor, uci)
  return r ? { index, variation: { ...variation, ...r } } : null
}

function GameViewer({ data }) {
  const [sp] = useSearchParams()
  const game = data?.game ?? {}
  const analysis = data?.analysis ?? null
  const moves = data?.moves?.length ? data.moves : null

  const { fens, plies } = useMemo(() => buildPositions(moves, game.pgn), [moves, game.pgn])
  const last = fens.length - 1
  const [nav, setNav] = useState(() => ({ index: Math.min(Number(sp.get('ply')) || 0, last), variation: null }))
  const [flipped, setFlipped] = useState(false)
  const [tab, setTab] = useState('moves')
  const prefs = useEnginePrefs()

  const index = Math.max(0, Math.min(nav.index, last))
  const variation = nav.variation
  const fen = variation ? (variation.cursor ? variation.moves[variation.cursor - 1].fen : fens[variation.base]) : fens[index]

  const engine = useEngineAnalysis(fen, { enabled: prefs.enabled, multipv: prefs.multipv })

  const goto = (i) => setNav({ index: Math.max(0, Math.min(i, last)), variation: null })
  const play = (uci) => {
    const n = stepNav(nav, uci, fens, plies)
    if (n) setNav(n)
    return !!n
  }
  const playMany = (ucis) => {
    let n = nav
    for (const u of ucis) {
      const next = stepNav(n, u, fens, plies)
      if (!next) break
      n = next
    }
    setNav(n)
  }
  const exitVariation = () => variation && goto(variation.base)
  const setCursor = (c) => setNav({ index, variation: { ...variation, cursor: c } })

  const navHandlers = variation
    ? {
        onFirst: () => setCursor(0),
        onPrev: () => (variation.cursor > 0 ? setCursor(variation.cursor - 1) : goto(variation.base - 1)),
        onNext: () => setCursor(Math.min(variation.moves.length, variation.cursor + 1)),
        onLast: () => setCursor(variation.moves.length),
      }
    : {
        onFirst: () => goto(0),
        onPrev: () => goto(index - 1),
        onNext: () => goto(index + 1),
        onLast: () => goto(last),
      }
  useNavKeys({ ...navHandlers, onFlip: () => setFlipped((f) => !f), onEscape: exitVariation })
  const input = useMoveInput(fen, play)

  const myColor = game.color === 'black' ? 'black' : 'white'
  const orientation = flipped ? (myColor === 'white' ? 'black' : 'white') : myColor

  // What is on the board right now.
  const row = !variation && index > 0 ? moves?.[index - 1] : null
  const ply = !variation && index > 0 ? plies[index - 1] : null
  const vNode = variation?.cursor ? variation.moves[variation.cursor - 1] : null
  const lastMove = vNode ? { from: vNode.from, to: vNode.to } : variation ? (variation.base ? plies[variation.base - 1] : null) : ply

  const isBad = row && BAD_LABELS.has(row.label) && row.best_uci && row.best_uci !== row.uci
  const arrows = []
  if (isBad) {
    const b = uciToMove(row.best_uci)
    arrows.push({ from: b.from, to: b.to, color: BEST_ARROW })
  }
  const top = engine.lines[0]
  if (top?.pv?.[0] && top.depth >= 8) {
    const m = uciToMove(top.pv[0])
    if (!isBad || top.pv[0] !== row.best_uci) arrows.push({ from: m.from, to: m.to, color: ENGINE_ARROW })
  }

  // Eval bar: live engine once it is a few plies deep, otherwise the stored server eval.
  let barScore = null
  let barSource = null
  if (engine.status === 'over') barScore = engine.over.score
  else if (top && top.depth >= 6) {
    barScore = top.score
    barSource = `live, depth ${top.depth}`
  } else if (!variation && moves) {
    barScore = index === 0 ? scoreFromCp(moves[0]?.cp_before ?? 20) : scoreFromCp(row?.cp_after)
    barSource = 'server analysis'
  }

  const listMoves = moves ?? plies.map((p, i) => ({ ply: i + 1, color: p.color, san: p.san }))
  const white = game.white ?? {}
  const black = game.black ?? {}
  const opening = analysis?.opening
  const clocks = clocksAt(moves, variation ? variation.base : index)
  const topSide = orientation === 'white' ? 'black' : 'white'
  const sides = { white, black }

  return (
    <div>
      <div className="mb-4">
        <Link to="/games" className="text-xs text-fg3 hover:text-fg inline-flex items-center gap-1">
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> All games
        </Link>
        <div className="flex flex-wrap items-end justify-between gap-2 mt-2">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold text-fg">
              {white.username ?? 'White'} <span className="text-fg3 font-normal">({white.rating ?? '?'})</span>
              <span className="text-fg3 font-normal mx-2">vs</span>
              {black.username ?? 'Black'} <span className="text-fg3 font-normal">({black.rating ?? '?'})</span>
            </h1>
            <p className="text-sm text-fg3 mt-0.5">
              <span className={`font-medium ${resultClass(game.result)}`}>{titleCase(game.result)}</span>
              {game.termination && ` by ${game.termination}`} · {titleCase(game.time_class)} {game.time_control} · {fmtDate(game.end_time)}
            </p>
            {(opening?.name || game.opening?.name) && (
              <p className="text-sm text-fg2 mt-1">
                {opening?.eco && <span className="text-fg3 mr-1">{opening.eco}</span>}
                {opening?.name ?? game.opening?.name}
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Link to={`/analysis?fen=${encodeURIComponent(fen)}`} className="btn text-xs">
              <Microscope className="w-3.5 h-3.5" aria-hidden="true" /> Analysis board
            </Link>
            {game.url && (
              <a href={game.url} target="_blank" rel="noreferrer" className="btn text-xs">
                Chess.com <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
              </a>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,600px)_minmax(0,1fr)] gap-4 lg:gap-6">
        <div className="space-y-2.5 min-w-0">
          <PlayerStrip side={sides[topSide]} color={topSide} accuracy={analysis?.accuracy} clock={clocks[topSide]} />
          <div className="flex gap-2">
            <EvalBar score={barScore} orientation={orientation} source={barSource} />
            <div className="flex-1 min-w-0">
              <Board
                id="viewer"
                fen={fen}
                orientation={orientation}
                lastMove={lastMove}
                arrows={arrows}
                badge={row?.label && ply ? { square: ply.to, label: row.label } : null}
                label={`Board after ${index ? `move ${moveNumber(index)} ${ply?.san ?? ''}` : 'the start'}`}
                {...input}
              />
            </div>
          </div>
          <PlayerStrip side={sides[orientation]} color={orientation} accuracy={analysis?.accuracy} clock={clocks[orientation]} />

          <NavControls
            {...navHandlers}
            onFlip={() => setFlipped((f) => !f)}
            flipped={flipped}
            atStart={variation ? false : index === 0}
            atEnd={variation ? variation.cursor === variation.moves.length : index === last}
          >
            <span className="text-xs text-fg3 num w-16 text-center" aria-live="polite">
              {variation ? 'variation' : `${index}/${last}`}
            </span>
          </NavControls>

          {moves ? (
            <EvalGraph moves={moves} current={variation ? variation.base : index} onSelect={goto} phases={analysis?.phases} />
          ) : (
            <p className="text-xs text-fg3 text-center">Server analysis is queued; the graph and move labels appear when it finishes.</p>
          )}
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

          <Coach
            row={row}
            ply={ply}
            index={index}
            variation={variation}
            fens={fens}
            engine={engine}
            onShowBest={() => {
              const n = stepNav({ index: index - 1, variation: null }, row.best_uci, fens, plies)
              if (n) setNav(n)
            }}
            onExit={exitVariation}
            onSelectVariation={setCursor}
          />

          <div className="flex items-center justify-between gap-2">
            <Segmented
              label="Panel"
              value={tab}
              onChange={setTab}
              options={[
                { value: 'moves', label: 'Moves' },
                { value: 'review', label: 'Game review' },
              ]}
            />
            <span className="text-xs text-fg3 hidden sm:inline">Drag or click pieces to try your own moves</span>
          </div>

          {tab === 'moves' ? (
            <Panel title="Moves" bodyClassName="p-2">
              <MoveList moves={listMoves} current={variation ? variation.base : index} onSelect={goto} className="max-h-80 lg:max-h-[24rem]" />
            </Panel>
          ) : (
            <Review analysis={analysis} moves={moves} white={white} black={black} chesscom={game.chesscom_accuracies} index={index} onSelect={goto} />
          )}
        </div>
      </div>
    </div>
  )
}

/** Clock left for each side after `index` plies (from the move rows), or null. */
function clocksAt(moves, index) {
  const out = { white: null, black: null }
  if (!moves) return out
  for (let i = Math.min(index, moves.length) - 1; i >= 0 && (out.white === null || out.black === null); i--) {
    const m = moves[i]
    if (out[m.color] === null && typeof m.clock_left === 'number') out[m.color] = m.clock_left
  }
  return out
}

function PlayerStrip({ side, color, accuracy, clock }) {
  const acc = accuracy?.[color]
  return (
    <div className="flex items-center justify-between gap-3 text-sm pl-7 sm:pl-8">
      <span className="flex items-center gap-2 min-w-0">
        <span className={`w-3 h-3 rounded-sm border border-line-strong ${color === 'black' ? 'bg-[#1c1c1c]' : 'bg-[#f5f5f5]'}`} aria-hidden="true" />
        <span className="font-medium text-fg truncate">{side?.username ?? titleCase(color)}</span>
        {side?.rating && <span className="text-fg3">({side.rating})</span>}
        {acc != null && <span className="text-fg3 text-xs num hidden sm:inline">· {pct(acc)} accuracy</span>}
      </span>
      {clock !== null && clock !== undefined && (
        <span className="num text-xs font-medium px-2 py-1 rounded-md border border-line bg-card text-fg2">{fmtSeconds(clock)}</span>
      )}
    </div>
  )
}

/** The explanation card for the move on the board (or the variation being explored). */
function Coach({ row, ply, index, variation, fens, engine, onShowBest, onExit, onSelectVariation }) {
  if (variation) {
    const top = engine.lines[0]
    return (
      <div className="surface-card px-4 py-3" aria-live="polite">
        <div className="flex items-center gap-2 text-sm">
          <span className="font-medium text-fg">Exploring a variation</span>
          {top && <span className="text-xs text-fg3 num">engine {formatScore(top.score)}</span>}
          <button type="button" className="btn !h-7 text-xs ml-auto" onClick={onExit}>
            <CornerUpLeft className="w-3.5 h-3.5" aria-hidden="true" /> Back to game
          </button>
        </div>
        <p className="text-sm mt-2 leading-relaxed">
          <button type="button" className={`text-xs mr-1 ${variation.cursor === 0 ? 'text-accent font-medium' : 'text-fg3'}`} onClick={() => onSelectVariation(0)}>
            from move {moveNumber(variation.base + 1)}
          </button>
          {variation.moves.map((m, i) => {
            const p = variation.base + i + 1
            const active = variation.cursor === i + 1
            return (
              <span key={i}>
                {(i === 0 || m.color === 'white') && <span className="text-fg3 num text-xs">{moveNumber(p)}</span>}
                <button
                  type="button"
                  onClick={() => onSelectVariation(i + 1)}
                  className={`px-1 rounded font-medium ${active ? 'bg-accent text-accent-fg' : 'text-fg2 hover:bg-hover'}`}
                >
                  {m.san}
                </button>{' '}
              </span>
            )
          })}
        </p>
        <p className="text-xs text-fg3 mt-1">Esc returns to the game. {fens.length - 1} moves in the game.</p>
      </div>
    )
  }
  if (!index) {
    return (
      <div className="surface-card px-4 py-3 text-sm text-fg3">
        Start position. Use ← and → to step through the game, click the graph, or drag a piece to explore.
      </div>
    )
  }
  if (!row) {
    return (
      <div className="surface-card px-4 py-3 text-sm text-fg2">
        <span className="font-semibold text-fg">{moveNumber(index)} {ply?.san}</span>
        <span className="text-fg3"> · the live engine shows the best continuation above.</span>
      </div>
    )
  }
  const meta = LABELS[row.label]
  const showBest = BAD_LABELS.has(row.label) && row.best_uci && row.best_uci !== row.uci
  const bestSan = showBest ? playUci(row.fen_before, row.best_uci)?.san ?? row.best_uci : null
  return (
    <div className="surface-card px-4 py-3" aria-live="polite">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {meta && <MoveBadge label={row.label} size="lg" />}
        <span className="font-semibold text-fg">
          {moveNumber(row.ply)} {row.san}
          {meta && <span className="font-normal text-fg2"> is {/^[aeiou]/i.test(meta.name) ? 'an' : 'a'} {meta.name.toLowerCase()} move</span>}
        </span>
        <span className="text-fg3 text-xs ml-auto num">
          {formatScore(scoreFromCp(row.cp_after))}
          {row.accuracy != null && ` · ${pct(row.accuracy, 0)} move accuracy`}
        </span>
      </div>
      {showBest && (
        <div className="flex flex-wrap items-center gap-2 mt-2">
          <p className="text-xs text-fg2">
            <Lightbulb className="inline w-3.5 h-3.5 mr-1 text-fg3 align-[-2px]" aria-hidden="true" />
            Best was <strong className="text-fg">{bestSan}</strong> (green arrow)
            {row.loss != null && <> · this cost {Number(row.loss).toFixed(1)}% win chance</>}
          </p>
          <button type="button" className="btn !h-7 text-xs ml-auto" onClick={onShowBest}>
            Play best move
          </button>
        </div>
      )}
      {row.motifs?.length > 0 && <p className="text-xs text-fg3 mt-1.5">Motifs: {row.motifs.map(titleCase).join(', ')}</p>}
      {row.move_time != null && <p className="text-xs text-fg3 mt-1">Spent {fmtSeconds(row.move_time)} on this move.</p>}
    </div>
  )
}

function Review({ analysis, moves, white, black, chesscom, index, onSelect }) {
  if (!analysis || !moves) {
    return (
      <div className="surface-card px-4 py-6 text-sm text-fg3 text-center">
        This game is still in the server analysis queue. Accuracy, move labels and key moments appear here automatically
        when it finishes. The live engine above works right now.
      </div>
    )
  }
  const phaseAcc = analysis.phases?.accuracy ?? {}
  const phases = ['opening', 'middlegame', 'endgame'].filter((p) => phaseAcc[p])
  const counts = analysis.counts ?? {}
  const shownLabels = LABEL_ORDER.filter((l) => (counts.white?.[l] ?? 0) + (counts.black?.[l] ?? 0) > 0)
  const keyMoments = (analysis.key_moments ?? []).filter((p) => p <= moves.length)

  return (
    <div className="space-y-3">
      <Panel title="Accuracy" bodyClassName="">
        <div className="grid grid-cols-2 divide-x divide-line border-b border-line">
          {[['white', white], ['black', black]].map(([c, s]) => (
            <div key={c} className="px-4 py-3 text-center">
              <p className="text-xs text-fg3 truncate">{s.username ?? titleCase(c)}</p>
              <p className="text-2xl font-semibold text-fg num mt-0.5">{pct(analysis.accuracy?.[c])}</p>
              {analysis.avg_loss?.[c] != null && (
                <p className="text-xs text-fg3 num mt-0.5" title="Average winning chances lost per move (expected points). Lower is better; unlike accuracy, it adds up across moves.">
                  {analysis.avg_loss[c].toFixed(1)}% lost / move
                </p>
              )}
              {chesscom?.[c] != null && (
                <p className="text-xs text-fg3 num" title="Chess.com's own CAPS accuracy for this game (its formula is not public)">
                  Chess.com {pct(chesscom[c])}
                </p>
              )}
            </div>
          ))}
        </div>
        <div className="overflow-x-auto">
          <table className="table-base">
            <tbody>
              {phases.map((p) => (
                <tr key={p}>
                  <td className="text-center">{pct(phaseAcc[p]?.white)}</td>
                  <th scope="row" className="text-fg2 font-medium px-3 py-2 text-center">{titleCase(p)}</th>
                  <td className="text-center">{pct(phaseAcc[p]?.black)}</td>
                </tr>
              ))}
              {shownLabels.map((l) => (
                <tr key={l}>
                  <td className="text-center font-medium">{counts.white?.[l] ?? 0}</td>
                  <th scope="row" className="font-normal px-3 py-1.5">
                    <span className="flex items-center justify-center gap-2 text-fg2">
                      <MoveBadge label={l} /> {LABELS[l].name}
                    </span>
                  </th>
                  <td className="text-center font-medium">{counts.black?.[l] ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {keyMoments.length > 0 && (
        <Panel title="Key moments">
          <ul className="flex flex-wrap gap-2">
            {keyMoments.map((p) => {
              const m = moves[p - 1]
              return (
                <li key={p}>
                  <button
                    type="button"
                    onClick={() => onSelect(p)}
                    aria-current={p === index ? 'step' : undefined}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs ${p === index ? 'border-accent text-fg' : 'border-line text-fg2 hover:bg-hover'}`}
                  >
                    {m?.label && <MoveBadge label={m.label} />}
                    {moveNumber(p)} {m?.san ?? ''}
                  </button>
                </li>
              )
            })}
          </ul>
        </Panel>
      )}
    </div>
  )
}
