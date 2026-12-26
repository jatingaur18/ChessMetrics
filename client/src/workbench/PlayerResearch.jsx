import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { params } from './data.js'

export default function PlayerResearch({
  request,
  target,
  findGames,
  act,
  refresh,
  drill,
  revision,
}) {
  const [own, setOwn] = useState('')
  const [fide, setFide] = useState('')
  const [opening, setOpening] = useState('')
  const puzzles = useQuery({
    queryKey: [request.base, 'themed-puzzles', opening, revision],
    queryFn: () => request('puzzles?' + params({ opening })),
    enabled: !!opening.trim(),
  })
  return (
    <details>
      <summary>Player identity, head-to-head and opening drills</summary>
      <div className="wb-filters">
        <label>
          FIDE ID
          <input value={fide} onChange={(e) => setFide(e.target.value)} />
        </label>
        <button
          disabled={!target || !fide}
          onClick={() =>
            act(async () => {
              await request('profile', { body: { player: target, fide } })
              refresh()
            }, 'Linked tournament identity')
          }
        >
          Link to opponent
        </button>
        <label>
          Your player name
          <input value={own} onChange={(e) => setOwn(e.target.value)} />
        </label>
        <button
          disabled={!target || !own}
          onClick={() => findGames({ head: own, opponent: target })}
        >
          Head-to-head games
        </button>
      </div>
      <div className="wb-filters">
        <label>
          Opening tag
          <input value={opening} onChange={(e) => setOpening(e.target.value)} />
        </label>
        <label className="wb-file">
          Import puzzle CSV
          <input
            type="file"
            accept=".csv"
            onChange={(e) => {
              const file = e.target.files[0]
              if (file)
                act(async () => {
                  const body = new FormData()
                  body.set('file', file)
                  const r = await request('puzzles', { body })
                  refresh()
                  return r.imported + ' puzzles imported'
                })
            }}
          />
        </label>
      </div>
      {puzzles.data?.map((p) => (
        <button key={p.id} onClick={() => drill(p)}>
          {p.opening} · {p.rating}
        </button>
      ))}
      {puzzles.error && <p role="alert">{puzzles.error.message}</p>}
    </details>
  )
}
