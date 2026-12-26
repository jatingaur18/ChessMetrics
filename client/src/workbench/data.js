import { Chess } from 'chess.js'
import { playUci } from '../lib/line.js'

const token =
  location.hash.slice(1) || sessionStorage.getItem('workbench-session')
if (token) sessionStorage.setItem('workbench-session', token)
if (location.hash) history.replaceState(null, '', location.pathname)

export async function api(path, options = {}) {
  const { body, signal } = options
  const form = body instanceof FormData
  const response = await fetch('/local/' + path, {
    signal,
    headers: {
      'X-Workbench': token || '',
      ...(body && !form && { 'Content-Type': 'application/json' }),
    },
    method: body ? 'POST' : 'GET',
    body: form ? body : JSON.stringify(body),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok)
    throw Error(result.error || 'Request failed (' + response.status + ')')
  return result
}

export const params = (object) =>
  new URLSearchParams(
    Object.entries(object).filter(([, v]) => v !== '' && v != null)
  )
export const startFen = new Chess().fen()
export function blank(fen = startFen) {
  return {
    headers: { Event: 'Analysis', Result: '*' },
    nodes: [
      {
        fen: new Chess(fen).fen(),
        parent: null,
        san: '',
        uci: '',
        nags: [],
        comment: '',
      },
    ],
  }
}
export function extend(nodes, start, moves) {
  const result = nodes.slice()
  let cursor = start
  for (const uci of moves) {
    const existing = result.findIndex(
      (n) => n.parent === cursor && n.uci === uci
    )
    if (existing >= 0) {
      cursor = existing
      continue
    }
    const move = playUci(result[cursor].fen, uci)
    if (!move) throw Error('Illegal move in this position')
    result.push({ ...move, parent: cursor, nags: [], comment: '' })
    cursor = result.length - 1
  }
  return { nodes: result, cursor }
}

export function children(nodes) {
  const byParent = nodes.map(() => [])
  nodes.forEach((n, i) => {
    if (n.parent != null) byParent[n.parent].push(i)
  })
  return byParent
}

export function reorder(nodes, cursor, remove) {
  const kids = children(nodes)
  const parent = nodes[cursor].parent
  kids[parent] = kids[parent].filter((i) => i !== cursor)
  if (!remove) kids[parent].unshift(cursor)
  const ordered = []
  let next = 0
  function visit(old, parentIndex) {
    const index = ordered.length
    ordered.push({ ...nodes[old], parent: parentIndex })
    if (old === (remove ? parent : cursor)) next = index
    kids[old].forEach((child) => visit(child, index))
  }
  visit(0, null)
  return { nodes: ordered, cursor: next }
}

export function mainPly(nodes, ply) {
  const kids = children(nodes)
  let index = 0
  while (ply-- > 0 && kids[index].length) index = kids[index][0]
  return index
}

export function download(text, name) {
  const url = URL.createObjectURL(
    new Blob([text], { type: 'application/x-chess-pgn' })
  )
  const a = document.createElement('a')
  a.href = url
  a.download = name + '.pgn'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const notation = (node) => {
  const [, turn, , , , number] = node.fen.split(' ')
  return turn === 'b'
    ? number + '. ' + node.san
    : Number(number) - 1 + '… ' + node.san
}
