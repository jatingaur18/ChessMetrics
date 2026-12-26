import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { useGames } from '../api/hooks.js'
import { useSearchParam } from '../lib/useSearchParam.js'
import { fmtDate, gameHref, num, pct, resultClass, titleCase } from '../lib/format.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import AnalyseMore from '../components/HistoryPicker.jsx'
import Panel from '../components/ui/Panel.jsx'
import Segmented from '../components/ui/Segmented.jsx'
import TimeClassFilter from '../components/ui/TimeClassFilter.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import { Empty, ErrorState, Loading } from '../components/ui/States.jsx'

const PAGE_SIZE = 25

export default function GamesPage() {
  const navigate = useNavigate()
  const [tc, setTc] = useSearchParam('time_class')
  const [result, setResult] = useSearchParam('result')
  const [color, setColor] = useSearchParam('color')
  const [opening, setOpening] = useSearchParam('opening')
  const [page, setPage] = useSearchParam('page', '1')
  const [openingDraft, setOpeningDraft] = useState(opening)

  const pageNum = Math.max(1, Number(page) || 1)
  const q = useGames({
    time_class: tc || undefined,
    result: result || undefined,
    color: color || undefined,
    opening: opening || undefined,
    page: pageNum,
    page_size: PAGE_SIZE,
  })
  const items = q.data?.items ?? []

  return (
    <div>
      <PageHeader title="Games" description="Every imported game. Open one for the full review.">
        <AnalyseMore />
      </PageHeader>

      <div className="flex flex-wrap items-center gap-2 mb-4">
        <TimeClassFilter value={tc} onChange={setTc} />
        <Segmented
          label="Result"
          value={result}
          onChange={setResult}
          options={[
            { value: '', label: 'Any result' },
            { value: 'win', label: 'Wins' },
            { value: 'draw', label: 'Draws' },
            { value: 'loss', label: 'Losses' },
          ]}
        />
        <Segmented
          label="Colour"
          value={color}
          onChange={setColor}
          options={[
            { value: '', label: 'Both' },
            { value: 'white', label: 'White' },
            { value: 'black', label: 'Black' },
          ]}
        />
        <form
          role="search"
          className="flex items-center gap-1"
          onSubmit={(e) => {
            e.preventDefault()
            setOpening(openingDraft.trim())
          }}
        >
          <label htmlFor="opening-filter" className="sr-only">
            Opening
          </label>
          <input
            id="opening-filter"
            className="input py-1 text-xs w-44"
            placeholder="Opening, e.g. Sicilian"
            value={openingDraft}
            onChange={(e) => setOpeningDraft(e.target.value)}
          />
          <button type="submit" className="btn px-2 py-1" aria-label="Filter by opening">
            <Search className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </form>
      </div>

      <Panel bodyClassName="">
        {q.isPending ? (
          <Loading />
        ) : q.isError ? (
          <ErrorState error={q.error} onRetry={q.refetch} />
        ) : !items.length ? (
          <Empty title="No games match these filters" />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="table-base">
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Opponent</th>
                    <th scope="col">Result</th>
                    <th scope="col" className="hidden md:table-cell">Opening</th>
                    <th scope="col" className="hidden sm:table-cell">Time</th>
                    <th scope="col">Accuracy</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((g) => (
                    <tr
                      key={g.id}
                      className="cursor-pointer"
                      onClick={(e) => {
                        if (e.target.closest("a, button")) return
                        navigate(gameHref(g.id))
                      }}
                    >
                      <td className="whitespace-nowrap">{fmtDate(g.end_time, { month: 'short', day: 'numeric', year: '2-digit' })}</td>
                      <td>
                        <Link to={gameHref(g.id)} className="text-fg font-medium hover:underline">
                          <span
                            className={`inline-block w-2.5 h-2.5 rounded-sm mr-2 align-middle border border-line-strong ${g.color === 'black' ? 'bg-[#1c1c1c]' : 'bg-[#f5f5f5]'}`}
                            aria-label={`You played ${g.color}`}
                            role="img"
                          />
                          {g.opponent?.username ?? 'Unknown'}
                        </Link>
                        <span className="text-fg3 text-xs ml-1">({num(g.opponent?.rating)})</span>
                      </td>
                      <td className={`font-medium ${resultClass(g.result)}`}>
                        {titleCase(g.result)}
                        {g.termination && <span className="text-fg3 text-xs font-normal ml-1 hidden lg:inline">· {g.termination}</span>}
                      </td>
                      <td className="hidden md:table-cell max-w-64 truncate" title={g.opening?.name}>
                        {g.opening?.eco && <span className="text-fg3 mr-1">{g.opening.eco}</span>}
                        {g.opening?.name ?? g.opening?.family ?? '–'}
                      </td>
                      <td className="hidden sm:table-cell whitespace-nowrap">
                        {titleCase(g.time_class)} <span className="text-fg3 text-xs">{g.time_control}</span>
                      </td>
                      <td className="whitespace-nowrap">
                        {g.analysed ? (
                          <>
                            <span className="text-fg font-semibold">{pct(g.accuracy)}</span>
                            <span className="text-fg3 text-xs ml-1">vs {pct(g.opponent_accuracy)}</span>
                          </>
                        ) : (
                          <span className="text-fg3 text-xs">Queued · open for live engine</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={pageNum} pageSize={q.data?.page_size ?? PAGE_SIZE} total={q.data?.total ?? 0} onPage={(p) => setPage(p)} />
          </>
        )}
      </Panel>
    </div>
  )
}
