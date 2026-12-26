import { createContext, useContext } from 'react'

/** { me, players, playerId, player, setPlayerId } provided by PlayerProvider. */
export const PlayerContext = createContext(null)

export function usePlayerContext() {
  return useContext(PlayerContext) || { me: null, players: [], playerId: null, player: null, setPlayerId: () => {} }
}

/** The selected player_id, passed as ?player= to every per-player endpoint. */
export function usePlayerId() {
  return usePlayerContext().playerId
}
