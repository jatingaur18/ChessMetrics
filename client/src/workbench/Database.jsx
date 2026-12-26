import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Database, FileUp, Search } from 'lucide-react'
import { params } from './data.js'

const columns = {
  white: 'White',
  black: 'Black',
  result: 'Result',
  event: 'Event',
  date: 'Date',
  eco: 'ECO',
  whiteelo: 'White Elo',
  blackelo: 'Black Elo',
}

export function FileButton({ children, onFile }) {
  return (
    <label className="wb-file">
      <FileUp size={15} />
      {children}
      <input
        type="file"
        accept=".pgn,text/plain"
        onChange={(e) => {
          const file = e.target.files[0]
          e.target.value = ''
          if (file) onFile(file)
        }}
      />
    </label>
  )
}

export default function DatabaseView({
  library,
  request,
  filters,
  setFilters,
  openGame,
  openStudy,
  importFile,
  busy,
  revision,
}) {
  const [sort, setSort] = useState({ sort: 'date', order: 'desc' })
  const [offset, setOffset] = useState(0)
  const [tab, setTab] = useState('Games')
  const [find, setFind] = useState('')
  const [selected, setSelected] = useState(null)
  const query = params({ ...filters, ...sort, offset }).toString()
  const games = useQuery({
    queryKey: [library, 'games', query, revision],
    queryFn: () => request('games?' + query),
  })
  const studies = useQuery({
    queryKey: [library, 'studies', revision],
    queryFn: () => request('studies'),
  })
  const change = (name, value) => {
    setOffset(0)
    setFilters({ ...filters, [name]: value })
  }
  const rows = games.data || []
  return (
    <section>
      <header className="wb-heading">
        <div>
          <small>DATABASE</small>
          <h1>{library}</h1>
        </div>
        <FileButton onFile={(f) => importFile(f, tab === 'Studies')}>
          Import {tab === 'Studies' ? 'study' : 'PGN'}
        </FileButton>
      </header>
      <div className="wb-tabs">
        {['Games', 'Studies'].map((t) => (
          <button
            className={tab === t ? 'active' : ''}
            key={t}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === 'Games' ? (
        <>
          <div className="wb-filters">
            <Search size={17} />
            {['white', 'black', 'event', 'eco'].map((k) => (
              <input
                aria-label={columns[k]}
                key={k}
                placeholder={columns[k]}
                value={filters[k] || ''}
                onChange={(e) => change(k, e.target.value)}
              />
            ))}
            <select
              aria-label="Result"
              value={filters.result || ''}
              onChange={(e) => change('result', e.target.value)}
            >
              <option value="">All results</option>
              {['1-0', '1/2-1/2', '0-1', '*'].map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
            <button
              onClick={() => {
                setFilters({})
                setOffset(0)
              }}
            >
              Clear
            </button>
          </div>
          <details>
            <summary>Date, rating and position filters</summary>
            <div className="wb-filters">
              {[
                'after',
                'before',
                'whiteMin',
                'whiteMax',
                'blackMin',
                'blackMax',
                'fen',
              ].map((k, i) => (
                <label key={k}>
                  {
                    [
                      'From date',
                      'To date',
                      'White Elo min',
                      'White Elo max',
                      'Black Elo min',
                      'Black Elo max',
                      'Position FEN',
                    ][i]
                  }
                  <input
                    value={filters[k] || ''}
                    placeholder={i < 2 ? 'YYYY.MM.DD' : ''}
                    onChange={(e) => change(k, e.target.value)}
                  />
                </label>
              ))}
              <label>
                FIDE ID
                <input
                  value={filters.fide || ''}
                  onChange={(e) => change('fide', e.target.value)}
                />
              </label>
              <select
                aria-label="Position match"
                value={filters.match || 'position'}
                onChange={(e) => change('match', e.target.value)}
              >
                <option value="position">Exact position</option>
                <option value="pawns">Pawn structure</option>
                <option value="material">Material balance</option>
              </select>
            </div>
          </details>
          {filters.fen && (
            <small>Position filter active {filters.move || ''}</small>
          )}
          {games.error && <p role="alert">{games.error.message}</p>}
          <div className="wb-scroll">
            <table>
              <thead>
                <tr>
                  {Object.entries(columns).map(([key, label]) => (
                    <th key={key}>
                      <button
                        onClick={() => {
                          setSort({
                            sort: key,
                            order:
                              sort.sort === key && sort.order === 'asc'
                                ? 'desc'
                                : 'asc',
                          })
                          setOffset(0)
                        }}
                      >
                        {label}{' '}
                        {sort.sort === key
                          ? sort.order === 'asc'
                            ? '↑'
                            : '↓'
                          : ''}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, 100).map((r) => (
                  <tr
                    className={selected === r.id ? 'selected' : ''}
                    key={r.id}
                    tabIndex={0}
                    onClick={() => setSelected(r.id)}
                    onDoubleClick={() => openGame(r)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') openGame(r)
                    }}
                  >
                    {Object.keys(columns).map((k) => (
                      <td key={k}>{r[k] || '—'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!rows.length && !games.error && (
            <div className="wb-empty">
              <Database />
              <h2>
                {games.isPending || busy
                  ? 'Loading games…'
                  : 'No games in this view'}
              </h2>
              <p>Import a PGN collection or adjust the filters.</p>
            </div>
          )}
          <footer>
            <button disabled={!offset} onClick={() => setOffset(offset - 100)}>
              Previous
            </button>
            <span>
              {rows.length ? offset + 1 : 0}–
              {offset + Math.min(rows.length, 100)}
            </span>
            <button
              disabled={rows.length <= 100}
              onClick={() => setOffset(offset + 100)}
            >
              Next
            </button>
            <button
              disabled={!rows.some((r) => r.id === selected)}
              onClick={() => openGame(rows.find((r) => r.id === selected))}
            >
              Open game
            </button>
          </footer>
        </>
      ) : (
        <>
          <input
            placeholder="Search studies, folders or tags"
            aria-label="Search studies"
            value={find}
            onChange={(e) => setFind(e.target.value)}
          />
          {studies.error && <p role="alert">{studies.error.message}</p>}
          <div className="wb-study-list">
            {studies.data
              ?.filter((s) =>
                [s.title, s.folder, s.tags]
                  .join(' ')
                  .toLowerCase()
                  .includes(find.toLowerCase())
              )
              .map((s) => (
                <button key={s.id} onClick={() => openStudy(s.id)}>
                  <strong>{s.title}</strong>
                  <small>
                    {[s.kind, s.folder, s.tags].filter(Boolean).join(' · ')}
                  </small>
                </button>
              ))}
          </div>
        </>
      )}
    </section>
  )
}
