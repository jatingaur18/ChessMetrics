import { usePlayerContext } from '../../state/player.js'

export default function PlayerSwitcher() {
  const { players, playerId, player, setPlayerId } = usePlayerContext()
  if (!players.length) return null

  if (players.length === 1) {
    return (
      <div className="flex items-center gap-2 min-w-0">
        <Avatar player={player} />
        <span className="text-sm font-medium text-fg truncate">{player?.username}</span>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2 min-w-0">
      <Avatar player={player} />
      <label htmlFor="player-switcher" className="sr-only">
        Active player
      </label>
      <select
        id="player-switcher"
        className="input py-1 text-sm max-w-44 truncate"
        value={playerId ?? ''}
        onChange={(e) => setPlayerId(e.target.value)}
      >
        {players.map((p) => (
          <option key={p.player_id} value={p.player_id}>
            {p.username} ({p.platform === 'library' ? 'Library' : p.platform === 'lichess' ? 'Lichess' : 'Chess.com'})
          </option>
        ))}
      </select>
    </div>
  )
}

function Avatar({ player }) {
  if (player?.avatar) {
    return <img src={player.avatar} alt="" className="w-7 h-7 rounded-full border border-line object-cover shrink-0" />
  }
  return (
    <span
      aria-hidden="true"
      className="w-7 h-7 rounded-full bg-track text-fg2 text-xs font-semibold flex items-center justify-center shrink-0"
    >
      {(player?.username ?? '?').slice(0, 1).toUpperCase()}
    </span>
  )
}
