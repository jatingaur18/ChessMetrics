// React Query hooks, one per endpoint in backend/CONTRACTS.md.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { api } from './client.js'
import { usePlayerId } from '../state/player.js'

const enc = encodeURIComponent

// ---------------------------------------------------------------- auth / me

export function useMe(options = {}) {
  return useQuery({
    queryKey: ['me'],
    queryFn: () => api.get('/api/me'),
    staleTime: 60_000,
    retry: false,
    ...options,
  })
}

export function useStartChesscom() {
  return useMutation({
    mutationFn: (username) => api.post('/api/auth/chesscom/start', { username }),
  })
}

/** mutate({ username, maxGames }): maxGames = "analyse my last N games" (optional). */
function useLoginMutation(path) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ username, maxGames }) => api.post(path, maxGames ? { username, max_games: maxGames } : { username }),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export const useVerifyChesscom = () => useLoginMutation('/api/auth/chesscom/verify')
export const useDevLogin = () => useLoginMutation('/api/auth/dev-login')

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post('/api/auth/logout'),
    onSettled: () => qc.clear(),
  })
}

// ---------------------------------------------------------------- sync

export function useSyncStatus() {
  return useQuery({
    queryKey: ['sync-status'],
    queryFn: () => api.get('/api/sync/status'),
    // Poll every 3 s while the import → analysis → puzzles pipeline is moving.
    refetchInterval: (query) => {
      const players = query.state.data?.players ?? []
      return players.some(isSyncBusy) ? 3000 : false
    },
  })
}

/** True while a player's import, analysis or puzzle/stats work is still running. */
export function isSyncBusy(p) {
  if (!p) return false
  if (p.stage) return p.stage !== 'done' && p.stage !== 'error'
  return (p.pending ?? 0) > 0 || p.status === 'running' || p.status === 'queued'
}

/**
 * Each time more games finish analysis, refetch everything derived from them so
 * charts and tables fill in while the backlog is still being worked through.
 */
export function useLiveRefresh(players) {
  const qc = useQueryClient()
  const sum = (f) => (players ?? []).reduce((n, p) => n + (f(p) ?? 0), 0)
  const analysed = sum((p) => p.analysed)
  const imported = sum((p) => p.imported)
  const mined = sum((p) => p.background?.mining)
  const background = sum((p) => (p.background?.mining ?? 0) + (p.background?.stats ?? 0))
  const prev = useRef({ analysed, imported, mined, background })
  useEffect(() => {
    const was = prev.current
    prev.current = { analysed, imported, mined, background }
    const keys = new Set()
    // New games arrived from Chess.com: the games list grows before analysis starts.
    if (imported > was.imported) keys.add('games')
    // More games analysed: every stat, chart and table can move.
    if (analysed > was.analysed) ['stats', 'games', 'mistakes'].forEach((k) => keys.add(k))
    // Puzzle mining progressed or the backlog drained: practice and stats catch up.
    if (mined < was.mined || (was.background > 0 && background === 0)) {
      ['stats', 'practice-stats', 'practice-next', 'mistakes'].forEach((k) => keys.add(k))
    }
    for (const key of keys) qc.invalidateQueries({ queryKey: [key] })
  }, [analysed, imported, mined, background, qc])
}

/** mutate() re-syncs; mutate(n) also saves "analyse my last n games" and imports up to n. */
export function useStartSync() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (maxGames) => api.post('/api/sync', typeof maxGames === 'number' ? { max_games: maxGames } : {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['sync-status'] }),
  })
}

// ---------------------------------------------------------------- games

export function useGames(filters = {}) {
  const player = usePlayerId()
  const params = { player, ...filters }
  return useQuery({
    queryKey: ['games', params],
    queryFn: () => api.get('/api/games', params),
    enabled: !!player,
    placeholderData: keepPreviousData,
  })
}

export function useGame(gameId) {
  return useQuery({
    queryKey: ['game', gameId],
    queryFn: () => api.get(`/api/games/${enc(gameId)}`),
    enabled: !!gameId,
    staleTime: 5 * 60_000,
    // Until the server analysis lands, check back so the review fills in by itself.
    refetchInterval: (query) => (query.state.data && !query.state.data.moves?.length ? 10_000 : false),
  })
}

// ---------------------------------------------------------------- stats

const STATS_PATHS = {
  overview: '/api/stats/overview',
  openings: '/api/stats/openings',
  phases: '/api/stats/phases',
  endgames: '/api/stats/endgames',
  time: '/api/stats/time',
  tactics: '/api/stats/tactics',
  weaknesses: '/api/weaknesses',
  plan: '/api/plan',
}

/** section: one of STATS_PATHS keys. params: { time_class, color, level, ... }. */
export function useStats(section, params = {}) {
  const player = usePlayerId()
  const all = { player, ...params }
  return useQuery({
    queryKey: ['stats', section, all],
    queryFn: () => api.get(STATS_PATHS[section], all),
    enabled: !!player,
    staleTime: 2 * 60_000,
    placeholderData: keepPreviousData,
    // The server answers with stale: true while it recomputes in the background
    // (big accounts during analysis); ask again shortly instead of waiting for the
    // next finished game.
    refetchInterval: (query) => (query.state.data?.stale ? 5000 : false),
  })
}

export const useOverview = (params) => useStats('overview', params)
export const useOpenings = (params) => useStats('openings', params)
export const usePhases = (params) => useStats('phases', params)
export const useEndgames = (params) => useStats('endgames', params)
export const useTimeStats = (params) => useStats('time', params)
export const useTactics = (params) => useStats('tactics', params)
export const useWeaknesses = (params) => useStats('weaknesses', params)
export const usePlan = (params) => useStats('plan', params)

// ---------------------------------------------------------------- practice

export function usePracticeNext({ limit = 10, motif } = {}) {
  const player = usePlayerId()
  const params = { limit, motif, player }
  return useQuery({
    queryKey: ['practice-next', params],
    queryFn: () => api.get('/api/practice/next', params),
    enabled: !!player,
    staleTime: Infinity, // a session works through one fetched batch
    refetchOnWindowFocus: false,
  })
}

export function usePracticeStats() {
  const player = usePlayerId()
  return useQuery({
    queryKey: ['practice-stats', player],
    queryFn: () => api.get('/api/practice/stats', { player }),
    enabled: !!player,
  })
}

export function useAnswer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ mistakeId, moves, ms, hintUsed }) =>
      api.post(`/api/practice/${enc(mistakeId)}/answer`, { moves, ms, hint_used: !!hintUsed }),
    onSuccess: (data) => {
      if (data?.done || data?.correct === false) qc.invalidateQueries({ queryKey: ['practice-stats'] })
    },
  })
}

export function useHint() {
  return useMutation({
    mutationFn: (mistakeId) => api.get(`/api/practice/hint/${enc(mistakeId)}`),
  })
}

export function useSuspend() {
  return useMutation({
    mutationFn: (mistakeId) => api.post(`/api/practice/${enc(mistakeId)}/suspend`),
  })
}

export function useMistakes(filters = {}) {
  const player = usePlayerId()
  const params = { player, ...filters }
  return useQuery({
    queryKey: ['mistakes', params],
    queryFn: () => api.get('/api/mistakes', params),
    enabled: !!player,
    placeholderData: keepPreviousData,
  })
}
