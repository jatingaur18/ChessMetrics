import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Chess } from 'chess.js'
import { CircleCheck, CircleX, Eye, Flame, Lightbulb, RefreshCw, SkipForward, EyeOff } from 'lucide-react'
import { useAnswer, useHint, usePracticeNext, usePracticeStats, useSuspend } from '../api/hooks.js'
import { applyUci, uciToMove } from '../lib/chess.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { fmtDate, gameHref, titleCase } from '../lib/format.js'
import Board from '../components/chess/Board.jsx'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import MotifChip from '../components/ui/MotifChip.jsx'
import { Empty, ErrorState, Loading } from '../components/ui/States.jsx'

const RATING_NAMES = { 1: 'Again', 2: 'Hard', 3: 'Good', 4: 'Easy' }
const PIECE_NAMES = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' }

export default function PracticePage() {
  const [motif, setMotif] = useSearchParam('motif')
  const next = usePracticeNext({ limit: 10, motif: motif || undefined })
  const stats = usePracticeStats()
  const [pos, setPos] = useState(0)
  const [session, setSession] = useState({ correct: 0, wrong: 0 })

  const all = next.data?.cards ?? []
  // The backend may ignore ?motif=, so filter here too.
  const cards = motif ? all.filter((c) => !c.motifs?.length || c.motifs.includes(motif)) : all
  const card = cards[pos]

  const loadMore = async () => {
    await next.refetch()
    setPos(0)
  }

  return (
    <div>
      <PageHeader title="Practice" description="Positions from your own games where you went wrong. Find the move you missed.">
        {motif && (
          <span className="flex items-center gap-2 text-xs text-fg3">
            Motif <MotifChip motif={motif} active />
            <button type="button" className="text-accent underline" onClick={() => { setMotif(''); setPos(0) }}>
              Clear
            </button>
          </span>
        )}
      </PageHeader>

      <ProgressStrip stats={stats.data} session={session} />

      {next.isPending ? (
        <Loading label="Loading your cards…" />
      ) : next.isError ? (
        <ErrorState error={next.error} onRetry={next.refetch} />
      ) : !card ? (
        <Panel>
          <Empty title={cards.length ? 'Session complete' : 'Nothing due right now'}>
            <p>
              {cards.length
                ? `You solved ${session.correct} of ${session.correct + session.wrong} this session.`
                : 'New cards appear as more of your games are analysed.'}
            </p>
            <button type="button" className="btn mt-3" onClick={loadMore} disabled={next.isFetching}>
              <RefreshCw className="w-4 h-4" aria-hidden="true" /> {next.isFetching ? 'Loading…' : 'Load more cards'}
            </button>
          </Empty>
        </Panel>
      ) : (
        <PracticeCard
          key={card.mistake_id}
          card={card}
          position={pos + 1}
          total={cards.length}
          onResult={(ok) => setSession((s) => (ok ? { ...s, correct: s.correct + 1 } : { ...s, wrong: s.wrong + 1 }))}
          onNext={() => setPos((p) => p + 1)}
          onMotif={(m) => {
            setMotif(m)
            setPos(0)
          }}
        />
      )}
    </div>
  )
}

function ProgressStrip({ stats, session }) {
  if (!stats) return null
  const reviewed = stats.reviewed_today ?? 0
  const goal = reviewed + (stats.due_now ?? 0)
  const pctDone = goal ? Math.min(100, (reviewed / goal) * 100) : 100
  return (
    <div className="surface-card px-4 py-3 mb-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-fg3">
        <span>
          <strong className="text-fg">{reviewed}</strong> reviewed today
        </span>
        <span>
          <strong className="text-fg">{stats.due_now ?? 0}</strong> due
        </span>
        <span>
          <strong className="text-fg">{stats.new_available ?? 0}</strong> new
        </span>
        {session.correct + session.wrong > 0 && (
          <span>
            Session <strong className="text-win">{session.correct}</strong> / <strong className="text-loss">{session.wrong}</strong>
          </span>
        )}
        {stats.retention != null && <span>Retention {Math.round((stats.retention <= 1 ? stats.retention * 100 : stats.retention))}%</span>}
        <span className="ml-auto inline-flex items-center gap-1 text-fg2">
          <Flame className="w-3.5 h-3.5 text-[var(--chart-2)]" aria-hidden="true" />
          {stats.streak_days ?? 0}-day streak
        </span>
      </div>
      <div
        className="progress-track mt-2"
        role="progressbar"
        aria-label="Today's reviews"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pctDone)}
      >
        <div className="progress-bar" style={{ width: `${pctDone}%` }} />
      </div>
    </div>
  )
}

function PracticeCard({ card, position, total, onResult, onNext, onMotif }) {
  const answer = useAnswer()
  const hint = useHint()
  const suspend = useSuspend()
  const myPrefix = card.color === 'black' ? 'b' : 'w'

  const [fen, setFen] = useState(card.start_fen)
  const [lastMove, setLastMove] = useState(null)
  const [userMoves, setUserMoves] = useState([])
  const [status, setStatus] = useState('play') // play | waiting | reply | solved | failed | solution
  const [result, setResult] = useState(null)
  const [wrong, setWrong] = useState(null)
  const [hintData, setHintData] = useState(null)
  const [error, setError] = useState(null)

  const startRef = useRef(0)
  const timers = useRef([])
  useEffect(() => {
    startRef.current = Date.now()
    const list = timers.current
    return () => list.forEach(clearTimeout)
  }, [])
  const later = (fn, ms) => timers.current.push(setTimeout(fn, ms))

  const finish = (ok, r) => {
    setResult(r)
    setStatus(ok ? 'solved' : 'failed')
    onResult(ok)
  }

  const onDrop = (from, to) => {
    if (status !== 'play') return false
    let move
    const g = new Chess(fen)
    try {
      move = g.move({ from, to, promotion: 'q' })
    } catch {
      return false
    }
    if (!move) return false
    const uci = `${from}${to}${move.promotion || ''}`
    const afterFen = g.fen()
    const moves = [...userMoves, uci]
    setFen(afterFen)
    setLastMove({ from, to })
    setUserMoves(moves)
    setHintData(null)
    setStatus('waiting')
    setError(null)

    answer.mutate(
      { mistakeId: card.mistake_id, moves, ms: Date.now() - startRef.current, hintUsed: !!hintData || hint.isSuccess },
      {
        onSuccess: (r) => {
          if (!r?.correct) {
            setWrong({ from, to })
            finish(false, r)
          } else if (r.done) {
            finish(true, r)
          } else if (r.expected_reply) {
            setStatus('reply')
            later(() => {
              const a = applyUci(afterFen, r.expected_reply)
              if (a) {
                setFen(a.fen)
                setLastMove({ from: a.move.from, to: a.move.to })
              }
              setStatus('play')
            }, 450)
          } else {
            setStatus('play')
          }
        },
        onError: (err) => {
          // Roll back so the user can try again.
          setFen(fen)
          setUserMoves(userMoves)
          setLastMove(null)
          setStatus('play')
          setError(err)
        },
      },
    )
    return true
  }

  const showSolution = () => {
    const line = result?.solution ?? []
    if (!line.length) return
    setStatus('solution')
    setWrong(null)
    setFen(card.start_fen)
    setLastMove(null)
    let f = card.start_fen
    line.forEach((uci, i) => {
      later(() => {
        const a = applyUci(f, uci)
        if (!a) return
        f = a.fen
        setFen(a.fen)
        setLastMove({ from: a.move.from, to: a.move.to })
      }, 500 + i * 800)
    })
  }

  const askHint = () =>
    hint.mutate(card.mistake_id, {
      onSuccess: (h) => setHintData(h?.hint ?? null),
    })

  const squareStyles = {}
  if (hintData?.from_square) squareStyles[hintData.from_square] = { boxShadow: 'inset 0 0 0 4px rgba(59,130,246,0.9)' }
  if (wrong) squareStyles[wrong.to] = { backgroundColor: 'rgba(220, 38, 38, 0.45)' }
  const firstSolution = status === 'failed' && result?.solution?.[0] ? uciToMove(result.solution[0]) : null

  const done = status === 'solved' || status === 'failed' || status === 'solution'
  const toMove = card.color === 'black' ? 'Black' : 'White'

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,520px)_minmax(0,1fr)] gap-4">
      <div className="space-y-2 min-w-0">
        <Board
          id="practice"
          fen={fen}
          orientation={card.color === 'black' ? 'black' : 'white'}
          lastMove={lastMove}
          squareStyles={squareStyles}
          arrows={firstSolution ? [{ from: firstSolution.from, to: firstSolution.to }] : []}
          draggable={status === 'play'}
          canDragPiece={({ piece }) => status === 'play' && piece?.pieceType?.[0] === myPrefix}
          onDrop={onDrop}
          label={`Practice board, ${toMove} to move`}
        />
        <p className="text-xs text-fg3 text-center">Drag a piece to make your move.</p>
      </div>

      <div className="space-y-4 min-w-0">
        <Panel title={`Card ${position} of ${total}`} subtitle={card.is_new ? 'New card' : card.due ? `Due ${fmtDate(card.due)}` : undefined}>
          <div className="space-y-3">
            <p className="text-sm text-fg">
              <strong>{toMove} to move.</strong>{' '}
              {card.mode === 'unique'
                ? 'Find the winning line. Keep going until the position is decided.'
                : 'Find a better move than the one played in the game.'}
            </p>
            <div className="flex flex-wrap gap-1.5">
              {card.phase && <MotifChip motif={card.phase} />}
              {card.opening_family && <MotifChip motif={card.opening_family} />}
              {(card.motifs ?? []).map((m) => (
                <MotifChip key={m} motif={m} onClick={() => onMotif(m)} />
              ))}
            </div>

            <div aria-live="polite" className="min-h-6">
              {status === 'waiting' && <p className="text-sm text-fg3">Checking…</p>}
              {status === 'reply' && <p className="text-sm text-win">Correct. Your opponent replies…</p>}
              {status === 'play' && userMoves.length > 0 && <p className="text-sm text-win">Good, keep going.</p>}
              {hintData && status === 'play' && (
                <p className="text-sm text-fg2">
                  Hint: move your {PIECE_NAMES[hintData.piece?.toLowerCase?.()] ?? 'piece'} on <strong>{hintData.from_square}</strong>.
                </p>
              )}
              {status === 'solved' && (
                <p className="text-sm text-win flex items-center gap-2">
                  <CircleCheck className="w-4 h-4" aria-hidden="true" /> Solved!
                </p>
              )}
              {status === 'failed' && (
                <p className="text-sm text-loss flex items-center gap-2">
                  <CircleX className="w-4 h-4" aria-hidden="true" /> Not the move.
                  {card.played_san && userMoves.length === 1 && <span className="text-fg3">In the game you played {card.played_san}.</span>}
                </p>
              )}
              {status === 'solution' && <p className="text-sm text-fg2">Showing the solution…</p>}
              {done && result && (
                <p className="text-xs text-fg3 mt-1">
                  {result.rating && `Rated ${RATING_NAMES[result.rating] ?? result.rating}. `}
                  {result.next_due && `Next review ${fmtDate(result.next_due)}.`}
                </p>
              )}
              {error && (
                <p role="alert" className="text-sm text-loss">
                  {error.message}
                </p>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              {!done && (
                <button type="button" className="btn" onClick={askHint} disabled={hint.isPending || !!hintData || status !== 'play'}>
                  <Lightbulb className="w-4 h-4" aria-hidden="true" /> Hint
                </button>
              )}
              {status === 'failed' && (
                <button type="button" className="btn" onClick={showSolution} disabled={!result?.solution?.length}>
                  <Eye className="w-4 h-4" aria-hidden="true" /> Show solution
                </button>
              )}
              {done ? (
                <button type="button" className="btn btn-accent" onClick={onNext}>
                  Next card <SkipForward className="w-4 h-4" aria-hidden="true" />
                </button>
              ) : (
                <button
                  type="button"
                  className="btn"
                  onClick={() => suspend.mutate(card.mistake_id, { onSuccess: onNext })}
                  disabled={suspend.isPending}
                  title="Never show this card again"
                >
                  <EyeOff className="w-4 h-4" aria-hidden="true" /> Suspend
                </button>
              )}
            </div>
          </div>
        </Panel>

        {card.game_id && (
          <p className="text-xs text-fg3">
            From your game{' '}
            <Link to={gameHref(card.game_id, card.ply)} className="text-accent underline">
              at move {Math.ceil((card.ply ?? 1) / 2)}
            </Link>
            {card.played_san ? ` (you played ${card.played_san})` : ''}
            {card.phase ? `, ${titleCase(card.phase)}` : ''}.
          </p>
        )}
      </div>
    </div>
  )
}
