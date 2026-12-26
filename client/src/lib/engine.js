// In-browser Stockfish (WASM, lite single-threaded build served from /engine/).
// One shared worker for the whole app. A new analyse() call stops the running
// search and starts the new one only after the engine confirms with `bestmove`,
// so info lines from an old position never leak into the new one.
import { useEffect, useRef, useState } from 'react'
import { Chess } from 'chess.js'
import { winFromCp } from './winpct.js'

const ENGINE_URL = `${import.meta.env.BASE_URL}engine/stockfish-18-lite-single.js`
export const ENGINE_NAME = 'Stockfish 18 lite'

class Engine {
  constructor() {
    this.worker = new Worker(ENGINE_URL)
    this.current = null // { id, fen, onInfo, onDone }
    this.pending = null
    this.stopping = false
    this.nextId = 1
    this.multipv = 0
    this.failed = null
    this.ready = new Promise((resolve, reject) => {
      this._resolveReady = resolve
      this.worker.onerror = (e) => {
        this.failed = e?.message || 'Engine failed to load'
        reject(new Error(this.failed))
      }
    })
    this.worker.onmessage = (e) => this._line(String(e.data))
    this.send('uci')
  }

  send(cmd) {
    this.worker.postMessage(cmd)
  }

  _line(line) {
    if (line === 'uciok') {
      this.send('setoption name Hash value 32')
      this.send('isready')
      return
    }
    if (line === 'readyok') {
      this._resolveReady?.()
      this._resolveReady = null
      return
    }
    if (line.startsWith('bestmove')) {
      const done = this.current
      this.current = null
      this.stopping = false
      if (done && !done.cancelled) done.onDone?.(line.split(' ')[1])
      this._startPending()
      return
    }
    if (line.startsWith('info') && this.current && !this.stopping) {
      const info = parseInfo(line, this.current.fen)
      if (info) this.current.onInfo(info)
    }
  }

  analyse(fen, { multipv = 3, depth = 22 } = {}, onInfo, onDone) {
    const id = this.nextId++
    this.pending = { id, fen, multipv, depth, onInfo, onDone }
    if (this.current) {
      this.current.cancelled = true
      if (!this.stopping) {
        this.stopping = true
        this.send('stop')
      }
    } else {
      this.ready.then(() => this._startPending()).catch(() => {})
    }
    return () => this.cancel(id)
  }

  cancel(id) {
    if (this.pending?.id === id) this.pending = null
    if (this.current?.id === id) {
      this.current.cancelled = true
      if (!this.stopping) {
        this.stopping = true
        this.send('stop')
      }
    }
  }

  _startPending() {
    if (this.current || !this.pending) return
    const job = this.pending
    this.pending = null
    this.current = job
    if (job.multipv !== this.multipv) {
      this.send(`setoption name MultiPV value ${job.multipv}`)
      this.multipv = job.multipv
    }
    this.send(`position fen ${job.fen}`)
    this.send(`go depth ${job.depth}`)
  }
}

let shared = null
export function getEngine() {
  if (!shared) shared = new Engine()
  return shared
}

/**
 * Parse a UCI `info` line. Scores are converted to White's point of view.
 * Returns { depth, multipv, score: {cp}|{mate}, pv: [uci], nodes, nps } or null.
 */
export function parseInfo(line, fen) {
  const t = line.split(' ')
  if (!t.includes('pv') || !t.includes('score')) return null
  if (t.includes('lowerbound') || t.includes('upperbound')) return null
  const num = (k) => {
    const i = t.indexOf(k)
    return i >= 0 ? Number(t[i + 1]) : undefined
  }
  const si = t.indexOf('score')
  const kind = t[si + 1]
  let value = Number(t[si + 2])
  if (fen.split(' ')[1] === 'b') value = -value
  const score = kind === 'mate' ? { mate: value } : { cp: value }
  return {
    depth: num('depth') ?? 0,
    multipv: num('multipv') ?? 1,
    score,
    pv: t.slice(t.indexOf('pv') + 1),
    nodes: num('nodes'),
    nps: num('nps'),
  }
}

/** White-POV win% (0..100) for an engine score. */
export function scoreWin(score) {
  if (!score) return null
  if (score.mate !== undefined) return score.mate > 0 ? 100 : score.mate < 0 ? 0 : 50
  return winFromCp(score.cp)
}

/** "+0.34", "-1.2", "M3", "-M2". */
export function formatScore(score) {
  if (!score) return '–'
  if (score.mate !== undefined) return `${score.mate < 0 ? '-' : ''}M${Math.abs(score.mate)}`
  const v = score.cp / 100
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}`
}

/** Server rows fold mates into cp as ±(100000-n). Convert to an engine-style score. */
export function scoreFromCp(cp) {
  if (cp === null || cp === undefined) return null
  if (Math.abs(cp) >= 90000) return { mate: (cp > 0 ? 1 : -1) * (100000 - Math.abs(cp)) }
  return { cp }
}

/** Game-over state of a position, or null while play continues. */
export function terminalState(fen) {
  try {
    const g = new Chess(fen)
    if (g.isCheckmate()) return { kind: 'checkmate', score: { mate: 0 }, winner: g.turn() === 'w' ? 'black' : 'white' }
    if (g.isStalemate()) return { kind: 'stalemate', score: { cp: 0 } }
    if (g.isInsufficientMaterial()) return { kind: 'insufficient material', score: { cp: 0 } }
    return null
  } catch {
    return { kind: 'invalid position', score: null }
  }
}

/**
 * Live analysis of `fen`. Restarts whenever fen / multipv / enabled change.
 * Returns { status: 'off'|'loading'|'thinking'|'done'|'over'|'error', lines, depth, nps, error, over }.
 * lines are sorted by multipv: [{ multipv, depth, score, pv }].
 */
export function useEngineAnalysis(fen, { enabled = true, multipv = 3, depth = 22 } = {}) {
  const [state, setState] = useState({ key: null, lines: [], depth: 0, nps: 0, done: false, error: null })
  const buf = useRef(null)
  const key = `${fen}|${multipv}|${depth}`
  const over = fen ? terminalState(fen) : null

  useEffect(() => {
    if (!enabled || !fen || over) return undefined
    let engine
    try {
      engine = getEngine()
    } catch (e) {
      queueMicrotask(() => setState((s) => ({ ...s, key, error: e.message })))
      return undefined
    }
    buf.current = { lines: [], depth: 0, nps: 0 }
    let timer = null
    const flush = (done = false) => {
      timer = null
      const b = buf.current
      if (!b) return
      setState({ key, lines: b.lines.filter(Boolean), depth: b.depth, nps: b.nps, done, error: null })
    }
    const cancel = engine.analyse(
      fen,
      { multipv, depth },
      (info) => {
        const b = buf.current
        if (!b) return
        b.lines[info.multipv - 1] = info
        if (info.multipv === 1) b.depth = info.depth
        if (info.nps) b.nps = info.nps
        if (!timer) timer = setTimeout(flush, 120)
      },
      () => {
        clearTimeout(timer)
        flush(true)
      },
    )
    engine.ready.catch((e) => setState((s) => ({ ...s, key, error: e.message })))
    return () => {
      clearTimeout(timer)
      buf.current = null
      cancel()
    }
    // `over` derives from fen
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled])

  if (!enabled) return { status: 'off', lines: [], depth: 0, nps: 0, over }
  if (over) return { status: 'over', lines: [], depth: 0, nps: 0, over }
  const fresh = state.key === key
  if (fresh && state.error) return { status: 'error', error: state.error, lines: [], depth: 0, nps: 0, over }
  if (!fresh) return { status: 'loading', lines: [], depth: 0, nps: 0, over }
  return { status: state.done ? 'done' : 'thinking', lines: state.lines, depth: state.depth, nps: state.nps, over }
}
