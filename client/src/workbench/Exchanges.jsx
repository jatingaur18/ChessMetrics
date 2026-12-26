import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

export function ReferenceUpdates({ request, act, refresh }) {
  const state = useQuery({
    queryKey: [request.base, 'twic-schedule'],
    queryFn: () => request('twic'),
    refetchInterval: 86400000,
    retry: false,
  })
  const due = state.data?.weekly && state.data?.due
  useEffect(() => {
    if (due)
      act(async () => {
        const r = await request('twic', { body: {} })
        refresh()
        return 'TWIC ' + r.issue + ' · ' + r.imported + ' games imported'
      })
  }, [due, request, act, refresh])
  return (
    <details>
      <summary>Reference database updates</summary>
      <div className="wb-filters">
        <button
          onClick={() =>
            act(async () => {
              const r = await request('twic', { body: {} })
              refresh()
              return 'TWIC ' + r.issue + ' · ' + r.imported + ' games imported'
            })
          }
        >
          Import latest TWIC games
        </button>
        <label>
          <input
            type="checkbox"
            checked={!!state.data?.weekly}
            onChange={(e) => {
              const weekly = e.target.checked
              act(async () => {
                await request('twic', { body: { weekly } })
                await state.refetch()
              })
            }}
          />
          Check weekly while open
        </label>
      </div>
    </details>
  )
}

export function LichessStudy({ request, act, doc, load }) {
  const [id, setId] = useState(''),
    [link, setLink] = useState('')
  return (
    <details>
      <summary>Lichess study exchange</summary>
      <div className="wb-filters">
        <input
          aria-label="Lichess study ID"
          placeholder="Study ID"
          value={id}
          onChange={(e) => setId(e.target.value.trim())}
        />
        <button
          disabled={id.length !== 8}
          onClick={() =>
            act(async () => {
              const chapters = await request('lichess-study', {
                body: { study: id },
              })
              load(chapters)
            })
          }
        >
          Import chapters
        </button>
        <button
          disabled={id.length !== 8}
          onClick={() => {
            if (
              window.confirm('Upload all chapters to Lichess study ' + id + '?')
            )
              act(async () => {
                const r = await request('lichess-study', {
                  body: { study: id, chapters: doc.chapters },
                })
                setLink(r.url)
                return 'Chapters uploaded'
              })
          }}
        >
          Upload chapters
        </button>
        {link && (
          <button
            onClick={() =>
              act(
                () => navigator.clipboard.writeText(link),
                'Study link copied'
              )
            }
          >
            Copy study link
          </button>
        )}
      </div>
    </details>
  )
}
