import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { useOpenings } from '../api/hooks.js'
import { adaptOpenings } from '../adapters/openings.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { gameHref, num, pct } from '../lib/format.js'
import { formatCp } from '../lib/winpct.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import Segmented from '../components/ui/Segmented.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import { Empty, ErrorState, Loading } from '../components/ui/States.jsx'

function ScoreCell({ row }) {
  const total = row.games || 0
  const w = total ? ((row.wins ?? 0) / total) * 100 : 0
  const d = total ? ((row.draws ?? 0) / total) * 100 : 0
  const l = total ? ((row.losses ?? 0) / total) * 100 : 0
  return (
    <div className="min-w-28">
      <div className="flex justify-between text-xs">
        <span className="text-fg font-semibold">{pct(row.score, 0)}</span>
        {row.wins != null && (
          <span className="text-fg3">
            {row.wins}/{row.draws ?? 0}/{row.losses ?? 0}
          </span>
        )}
      </div>
      {total > 0 && row.wins != null && (
        <div className="flex h-1.5 mt-1 rounded-full overflow-hidden gap-px bg-card" aria-hidden="true">
          <span style={{ width: `${w}%`, backgroundColor: 'var(--win)' }} />
          <span style={{ width: `${d}%`, backgroundColor: 'var(--draw)' }} />
          <span style={{ width: `${l}%`, backgroundColor: 'var(--loss)' }} />
        </div>
      )}
    </div>
  )
}

function Row({ row, depth, expanded, onToggle }) {
  const canExpand = depth === 0 && row.variations.length > 0
  return (
    <tr className={depth ? 'bg-inset' : ''}>
      <td className={depth ? 'pl-9' : ''}>
        <div className="flex items-center gap-1.5 min-w-48">
          {depth === 0 &&
            (canExpand ? (
              <button
                type="button"
                onClick={onToggle}
                aria-expanded={expanded}
                aria-label={`${expanded ? 'Hide' : 'Show'} variations of ${row.name}`}
                className="p-0.5 rounded hover:bg-hover"
              >
                <ChevronRight className={`w-4 h-4 transition-transform ${expanded ? 'rotate-90' : ''}`} aria-hidden="true" />
              </button>
            ) : (
              <span className="w-5" />
            ))}
          <span className={depth ? 'text-fg2' : 'text-fg font-medium'}>{row.name}</span>
          {row.eco && <span className="text-fg3 text-xs">{row.eco}</span>}
        </div>
      </td>
      <td>{num(row.games)}</td>
      <td>
        <ScoreCell row={row} />
      </td>
      <td>{pct(row.accuracy)}</td>
      <td className={row.evalOutOfBook > 50 ? 'status-win' : row.evalOutOfBook < -50 ? 'status-loss' : ''}>{row.evalOutOfBook == null ? '–' : formatCp(row.evalOutOfBook)}</td>
      <td>{row.mistakes == null ? '–' : num(row.mistakes, 2)}</td>
      <td>
        <div className="flex gap-2">
          {row.examples.slice(0, 3).map((e, i) => (
            <Link key={`${e.gameId}-${i}`} to={gameHref(e.gameId, e.ply)} className="text-accent underline text-xs" aria-label={`Example game ${i + 1} for ${row.name}`}>
              #{i + 1}
            </Link>
          ))}
        </div>
      </td>
    </tr>
  )
}

export default function OpeningsPage() {
  const [color, setColor] = useSearchParam('color', 'white')
  const [tc, setTc] = useSearchParam('tc')
  const [open, setOpen] = useState(() => new Set())
  const params = { color, time_class: tc || undefined }
  const families = useOpenings({ ...params, level: 'family' })
  const variations = useOpenings({ ...params, level: 'variation' })
  const rows = adaptOpenings(families.data, variations.data)

  const toggle = (key) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  return (
    <div>
      <PageHeader title="Openings" description="Your repertoire by colour. Expand a family to see its variations.">
        <Segmented
          label="Colour"
          value={color}
          onChange={setColor}
          options={[
            { value: 'white', label: 'As White' },
            { value: 'black', label: 'As Black' },
          ]}
        />
        <TimeClassFilter value={tc} onChange={setTc} />
      </PageHeader>

      <Panel bodyClassName="" subtitle="Eval out of book is from your side, in pawns, at the first non-book move.">
        {families.isPending ? (
          <Loading />
        ) : families.isError ? (
          <ErrorState error={families.error} onRetry={families.refetch} />
        ) : !rows.length ? (
          <Empty title="No openings yet" />
        ) : (
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead>
                <tr>
                  <th scope="col">Opening</th>
                  <th scope="col">Games</th>
                  <th scope="col">Score (W/D/L)</th>
                  <th scope="col">Accuracy</th>
                  <th scope="col">Eval out of book</th>
                  <th scope="col">Mistakes / game</th>
                  <th scope="col">Examples</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((f) => (
                  <Fragment key={f.key}>
                    <Row row={f} depth={0} expanded={open.has(f.key)} onToggle={() => toggle(f.key)} />
                    {open.has(f.key) && f.variations.map((v) => <Row key={v.key} row={v} depth={1} />)}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  )
}
