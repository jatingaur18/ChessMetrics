import { Link } from 'react-router-dom'
import { useMistakes } from '../api/hooks.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { fmtDate, gameHref, titleCase } from '../lib/format.js'
import { uciToMove } from '../lib/chess.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Segmented from '../components/ui/Segmented.jsx'
import MotifChip from '../components/ui/MotifChip.jsx'
import MoveBadge from '../components/ui/MoveBadge.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import Board from '../components/chess/Board.jsx'
import { Empty, ErrorState, Loading } from '../components/ui/States.jsx'

const PAGE_SIZE = 20

export default function MistakesPage() {
  const [kind, setKind] = useSearchParam('kind')
  const [phase, setPhase] = useSearchParam('phase')
  const [motif, setMotif] = useSearchParam('motif')
  const [page, setPage] = useSearchParam('page', '1')
  const pageNum = Math.max(1, Number(page) || 1)
  const q = useMistakes({ kind: kind || undefined, phase: phase || undefined, motif: motif || undefined, page: pageNum })
  const items = q.data?.items ?? []

  return (
    <div>
      <PageHeader title="Mistakes" description="Every mistake and blunder found in your analysed games." />
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <Segmented
          label="Kind"
          value={kind}
          onChange={setKind}
          options={[
            { value: '', label: 'All kinds' },
            { value: 'missed_tactic', label: 'Missed tactic' },
            { value: 'allowed_tactic', label: 'Allowed tactic' },
            { value: 'positional', label: 'Positional' },
          ]}
        />
        <Segmented
          label="Phase"
          value={phase}
          onChange={setPhase}
          options={[
            { value: '', label: 'All phases' },
            { value: 'opening', label: 'Opening' },
            { value: 'middlegame', label: 'Middlegame' },
            { value: 'endgame', label: 'Endgame' },
          ]}
        />
        {motif && (
          <span className="flex items-center gap-2 text-xs text-fg3">
            <MotifChip motif={motif} active />
            <button type="button" className="text-accent underline" onClick={() => setMotif('')}>
              Clear motif
            </button>
          </span>
        )}
      </div>

      {q.isPending ? (
        <Loading />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={q.refetch} />
      ) : !items.length ? (
        <Empty title="No mistakes match" />
      ) : (
        <>
          <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {items.map((m, i) => {
              const best = uciToMove(m.best_uci)
              const id = m._id ?? m.mistake_id ?? `${m.game_id}:${m.ply}`
              return (
                <li key={id} className="surface-card p-3 space-y-2">
                  {m.fen_before && (
                    <Board
                      id={`mistake-${i}`}
                      fen={m.fen_before}
                      orientation={m.color === 'black' ? 'black' : 'white'}
                      arrows={best ? [{ from: best.from, to: best.to }] : []}
                      label={`Position before ${m.played_san ?? 'the mistake'}`}
                      animationMs={0}
                    />
                  )}
                  <div className="flex items-center gap-2 text-sm">
                    {m.judgement && <MoveBadge label={m.judgement} withText />}
                    <span className="text-fg font-medium">You played {m.played_san ?? m.played_uci}</span>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {m.kind && <MotifChip motif={m.kind} />}
                    {m.phase && <MotifChip motif={m.phase} />}
                    {(m.motifs ?? []).map((t) => (
                      <MotifChip key={t} motif={t} onClick={() => setMotif(t)} active={t === motif} />
                    ))}
                  </div>
                  <p className="text-xs text-fg3">
                    {titleCase(m.time_class)} · {fmtDate(m.end_time)}
                    {m.opening_family ? ` · ${m.opening_family}` : ''}
                  </p>
                  <div className="flex gap-3 text-xs">
                    <Link to={gameHref(m.game_id, m.ply)} className="text-accent underline">
                      Open game
                    </Link>
                    {m.motifs?.[0] && (
                      <Link to={`/practice?motif=${encodeURIComponent(m.motifs[0])}`} className="text-accent underline">
                        Practise {titleCase(m.motifs[0])}
                      </Link>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
          <Pagination page={pageNum} pageSize={q.data?.page_size ?? PAGE_SIZE} total={q.data?.total ?? 0} onPage={setPage} />
        </>
      )}
    </div>
  )
}
