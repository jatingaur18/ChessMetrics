// Small tolerant-mapping helpers shared by the stats adapters.
import { toPct } from '../lib/format.js'

/** First value that is not undefined/null among obj[k] for each key (dot paths allowed). */
export function pick(obj, ...keys) {
  if (!obj) return undefined
  for (const k of keys) {
    const v = k.split('.').reduce((o, part) => (o == null ? undefined : o[part]), obj)
    if (v !== undefined && v !== null) return v
  }
  return undefined
}

/** Return the value if it is an array, else the first array found under keys. */
export function asArray(value, ...keys) {
  if (Array.isArray(value)) return value
  if (value && typeof value === 'object') {
    for (const k of keys) {
      if (Array.isArray(value[k])) return value[k]
    }
  }
  return []
}

/** {a: {...}, b: {...}} -> [{key:'a', ...}, ...]; arrays pass through. */
export function entries(value, keyName = 'key') {
  if (Array.isArray(value)) return value
  if (!value || typeof value !== 'object') return []
  return Object.entries(value).map(([k, v]) => (v && typeof v === 'object' ? { [keyName]: k, ...v } : { [keyName]: k, value: v }))
}

export const numOrNull = (v) => (v === undefined || v === null || Number.isNaN(Number(v)) ? null : Number(v))
export const pctOrNull = (v) => toPct(numOrNull(v))

/** Normalise an example-game reference: "chesscom:..." or {game_id|id, ...}. */
export function exampleGame(x) {
  if (!x) return null
  if (typeof x === 'string') return { gameId: x }
  const gameId = pick(x, 'game_id', 'id', '_id')
  return gameId
    ? {
        gameId,
        ply: pick(x, 'ply'),
        label: pick(x, 'label', 'opponent.username', 'opponent', 'title'),
        result: pick(x, 'result'),
        endTime: pick(x, 'end_time', 'date'),
      }
    : null
}

export const PHASES = ['opening', 'middlegame', 'endgame']
