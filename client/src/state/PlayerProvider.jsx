import { useMemo, useState } from 'react'
import { PlayerContext } from './player.js'
import { readStorage, writeStorage } from '../lib/storage.js'

const KEY = 'cm.selectedPlayer'

export default function PlayerProvider({ me, children }) {
  const [chosen, setChosen] = useState(() => readStorage(KEY, null))
  const players = useMemo(() => me?.players ?? [], [me])

  // Only honour a stored choice if it is still one of the user's linked players.
  const playerId = players.some((p) => p.player_id === chosen)
    ? chosen
    : me?.primary_player ?? players[0]?.player_id ?? null

  const value = useMemo(
    () => ({
      me,
      players,
      playerId,
      player: players.find((p) => p.player_id === playerId) ?? null,
      setPlayerId: (id) => {
        setChosen(id)
        writeStorage(KEY, id)
      },
    }),
    [me, players, playerId],
  )

  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>
}
