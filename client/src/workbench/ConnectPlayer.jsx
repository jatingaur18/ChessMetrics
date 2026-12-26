import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client.js'
import { writeStorage } from '../lib/storage.js'

const library =
  new URLSearchParams(location.search).get('library') || 'My games'
const librarySource = 'library'

export default function ConnectPlayer() {
  const navigate = useNavigate()
  const cache = useQueryClient()
  const [source, setSource] = useState(librarySource)
  const [player, setPlayer] = useState('')
  const [limit, setLimit] = useState(100)
  const names = useQuery({
    queryKey: ['library-players', library],
    queryFn: () => api.get('/api/desktop/players', { library }),
  })
  const me = useQuery({
    queryKey: ['me'],
    queryFn: () => api.get('/api/me'),
    retry: false,
  })
  const choice =
    source === librarySource ? player || names.data?.[0] || '' : player
  const connect = useMutation({
    mutationFn: () =>
      api.post('/api/desktop/connect', {
        source,
        player: choice,
        limit,
        library,
      }),
    onSuccess: (data) => {
      writeStorage('cm.selectedPlayer', data.primary_player)
      cache.setQueryData(['me'], data)
      cache.invalidateQueries()
      navigate('/', { replace: true })
    },
  })
  return (
    <main className="max-w-xl mx-auto p-6 sm:p-10 space-y-5">
      <h1 className="text-3xl font-semibold">Player career</h1>
      <p className="text-fg2">
        Choose a player to analyse their games, review mistakes and train on
        this computer.
      </p>
      {me.data?.players?.length > 0 && (
        <button className="btn" onClick={() => navigate('/')}>
          Return to dashboard
        </button>
      )}
      <form
        className="surface-card p-5 grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          connect.mutate()
        }}
      >
        <label>
          Game source
          <select
            className="input w-full"
            value={source}
            onChange={(e) => {
              setSource(e.target.value)
              setPlayer('')
            }}
          >
            <option value="library">{library}</option>
            <option value="chesscom">Chess.com</option>
            <option value="lichess">Lichess</option>
          </select>
        </label>
        <label>
          Player
          {source === librarySource ? (
            <select
              className="input w-full"
              value={choice}
              onChange={(e) => setPlayer(e.target.value)}
            >
              {!names.data?.length && (
                <option value="">Import a PGN in Database first</option>
              )}
              {names.data?.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          ) : (
            <input
              className="input w-full"
              required
              value={player}
              onChange={(e) => setPlayer(e.target.value)}
              placeholder="Username"
            />
          )}
        </label>
        <label>
          Recent games
          <select
            className="input w-full"
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
          >
            {[50, 100, 250, 500, 1000, 2000].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        {(connect.error || names.error) && (
          <p role="alert">{(connect.error || names.error).message}</p>
        )}
        <button
          className="btn btn-accent"
          disabled={!choice.trim() || connect.isPending}
        >
          {connect.isPending ? 'Importing…' : 'Open player career'}
        </button>
      </form>
    </main>
  )
}
