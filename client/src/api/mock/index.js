// Dev-only mock transport (VITE_MOCK=1). Serves fixture JSON shaped like backend/CONTRACTS.md.
// Stats sub-shapes follow the assumptions documented in src/adapters/*.
import { Chess } from 'chess.js'
import { setMockHandler } from '../client.js'
import { MOCK_GAME_ID, MOCK_PLAYER_ID, buildMockGame } from './game.js'

const ALT_PLAYER_ID = 'chesscom:mock-alt-uuid'
const delay = (ms) => new Promise((r) => setTimeout(r, ms))

class MockError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

const detailed = buildMockGame()

const state = {
  loggedIn: true,
  installedAt: Date.now(),
  reviewedToday: 3,
  pendingCode: null,
  maxGames: 60, // "analyse my last N games": the scripted run below imports this many
  runStartedAt: Date.now(),
}

function setHistory(body) {
  if (body?.max_games) {
    state.maxGames = Number(body.max_games)
    state.runStartedAt = Date.now()
  }
}

// ------------------------------------------------------------------ fixtures

const me = () => ({
  user_id: '66f0c0ffee0000000000mock',
  primary_player: MOCK_PLAYER_ID,
  players: [
    {
      player_id: MOCK_PLAYER_ID,
      platform: 'chesscom',
      username: 'demo_player',
      avatar: null,
      ratings: { rapid: { last: 1548, best: 1602 }, blitz: { last: 1421, best: 1490 }, bullet: { last: 1180, best: 1255 } },
    },
    { player_id: ALT_PLAYER_ID, platform: 'chesscom', username: 'demo_alt', avatar: null, ratings: { blitz: { last: 1300, best: 1350 } } },
  ],
})

const OPPONENTS = ['opponent_demo', 'knightowl', 'pawnstorm77', 'endgame_ed', 'fianchetto_fan', 'blitzkrieg', 'castle_queen', 'rookie_rook']
const OPENINGS = [
  { family: 'Pirc Defense', name: 'Pirc Defense: Byrne Variation', eco: 'B07' },
  { family: 'Sicilian Defense', name: 'Sicilian Defense: Najdorf Variation', eco: 'B90' },
  { family: 'Italian Game', name: 'Italian Game: Giuoco Pianissimo', eco: 'C50' },
  { family: "Queen's Gambit Declined", name: "Queen's Gambit Declined: Exchange Variation", eco: 'D35' },
  { family: 'Caro-Kann Defense', name: 'Caro-Kann Defense: Advance Variation', eco: 'B12' },
  { family: 'London System', name: 'Queen Pawn Game: London System', eco: 'D02' },
]
const TCS = ['rapid', 'blitz', 'blitz', 'bullet', 'rapid', 'daily']
const RESULTS = ['win', 'loss', 'win', 'draw', 'loss', 'win', 'win']
const TERMS = { win: 'resign', loss: 'checkmate', draw: 'repetition' }

const allGames = Array.from({ length: 64 }, (_, i) => {
  if (i === 0) {
    const { white, black, pgn, ...item } = detailed.game
    void white
    void black
    void pgn
    return item
  }
  const result = RESULTS[i % RESULTS.length]
  const tc = TCS[i % TCS.length]
  const op = OPENINGS[i % OPENINGS.length]
  const d = new Date(Date.UTC(2026, 8, 30) - i * 86400000 * 0.9)
  return {
    id: `chesscom:00000000-mock-4f1d-9d8e-${String(i + 1).padStart(12, '0')}`,
    url: 'https://www.chess.com/game/live/0',
    end_time: d.toISOString(),
    time_class: tc,
    time_control: tc === 'rapid' ? '600' : tc === 'blitz' ? '180+2' : tc === 'bullet' ? '60' : '1/86400',
    color: i % 2 ? 'black' : 'white',
    opponent: { username: OPPONENTS[i % OPPONENTS.length], rating: 1400 + ((i * 37) % 220) },
    rating: 1430 + ((i * 53) % 160),
    result,
    termination: i % 9 === 4 ? 'timeout' : TERMS[result],
    accuracy: i < 50 ? 62 + ((i * 29) % 30) : null,
    opponent_accuracy: i < 50 ? 60 + ((i * 41) % 30) : null,
    opening: op,
    analysed: i < 50,
  }
})

function months(n) {
  const out = []
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(Date.UTC(2026, 8 - i, 1))
    out.push(`${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`)
  }
  return out
}
const M = months(12)

const overview = {
  games_analysed: 812,
  games_total: 1034,
  accuracy: 76.4,
  record: { wins: 512, draws: 61, losses: 461 },
  rating_history: M.flatMap((m, i) => [
    { date: m, time_class: 'rapid', rating: 1450 + i * 9 + ((i * 13) % 20) },
    { date: m, time_class: 'blitz', rating: 1380 + i * 4 + ((i * 7) % 30) },
    { date: m, time_class: 'bullet', rating: 1210 - i * 2 + ((i * 11) % 25) },
  ]),
  accuracy_trend: M.map((m, i) => ({ period: m, accuracy: 72 + i * 0.4 + ((i * 7) % 4), games: 60 + i })),
  skills: {
    opening: { percentile: 64 },
    tactics: { percentile: 41 },
    middlegame: { percentile: 55 },
    endgame: { percentile: 33 },
    advantage_capitalization: { percentile: 47 },
    resourcefulness: { percentile: 70 },
    time_management: { percentile: 28 },
  },
}

const ex = (i, ply) => ({ game_id: allGames[i].id, ply, opponent: allGames[i].opponent.username })

const openingsFamilies = (color) =>
  OPENINGS.map((o, i) => ({
    family: o.family,
    eco: o.eco,
    games: 120 - i * 15 + (color === 'black' ? 7 : 0),
    wins: 60 - i * 7,
    draws: 8 - i,
    losses: 52 - i * 7 + (color === 'black' ? 7 : 0),
    accuracy: 78 - i * 1.5,
    eval_out_of_book: 35 - i * 22,
    mistakes_per_game: 0.6 + i * 0.15,
    example_games: [ex(i, 18), ex(i + 6, 22)],
  }))

const openingsVariations = (color) =>
  OPENINGS.flatMap((o, i) =>
    ['Main Line', 'Early Deviation', 'Sideline'].map((v, j) => ({
      family: o.family,
      variation: `${o.family}: ${v}`,
      eco: o.eco,
      games: Math.round((120 - i * 15) / (j + 1.6)) + (color === 'black' ? 2 : 0),
      wins: Math.round((60 - i * 7) / (j + 1.6)),
      draws: Math.max(0, 4 - j),
      losses: Math.round((52 - i * 7) / (j + 1.6)),
      accuracy: 77 - i - j * 2,
      eval_out_of_book: 40 - i * 20 - j * 15,
      mistakes_per_game: 0.5 + i * 0.1 + j * 0.2,
      example_games: [ex(i + j, 16)],
    })),
  )

const phases = {
  games: 812,
  by_phase: {
    opening: { accuracy: 84.2, games_reached: 812, blunders_per_100: 0.8, mistakes_per_100: 1.6 },
    middlegame: { accuracy: 71.5, games_reached: 790, blunders_per_100: 3.4, mistakes_per_100: 4.1 },
    endgame: { accuracy: 66.8, games_reached: 402, blunders_per_100: 4.2, mistakes_per_100: 3.8 },
  },
  trend: M.map((m, i) => ({ period: m, opening: 82 + (i % 3), middlegame: 69 + i * 0.3, endgame: 63 + i * 0.5 })),
}

const endgames = {
  overall: { games: 402, accuracy: 66.8, conversion_rate: 0.71, save_rate: 0.24 },
  by_type: [
    { type: 'rook', games: 132, accuracy: 64.2, conversion_rate: 0.66, conversion_n: 58, save_rate: 0.21, save_n: 47, score: 0.52 },
    { type: 'pawn', games: 61, accuracy: 70.1, conversion_rate: 0.82, conversion_n: 28, save_rate: 0.12, save_n: 17, score: 0.55 },
    { type: 'queen', games: 44, accuracy: 61.3, conversion_rate: 0.7, conversion_n: 20, save_rate: 0.3, save_n: 13, score: 0.5 },
    { type: 'minor_piece', games: 79, accuracy: 68.9, conversion_rate: 0.74, conversion_n: 35, save_rate: 0.28, save_n: 25, score: 0.54 },
    { type: 'rook_vs_minor', games: 33, accuracy: 65.0, conversion_rate: 0.69, conversion_n: 16, save_rate: 0.33, save_n: 9, score: 0.51 },
    { type: 'queen_vs_rook', games: 9, accuracy: 72.4, conversion_rate: 0.86, conversion_n: 7, save_rate: null, save_n: 0, score: 0.78 },
  ],
  blown_wins: [
    { ...ex(3, 71), type: 'rook', end_time: allGames[3].end_time },
    { ...ex(11, 88), type: 'pawn', end_time: allGames[11].end_time },
    { ...ex(20, 64), type: 'queen', end_time: allGames[20].end_time },
  ],
}

const time = {
  clock_bands: [
    { band: '<5%', moves: 820, blunders_per_100: 9.8, mistakes_per_100: 7.2, accuracy: 52.1 },
    { band: '5–10%', moves: 1310, blunders_per_100: 6.1, mistakes_per_100: 5.9, accuracy: 60.4 },
    { band: '10–25%', moves: 4200, blunders_per_100: 3.2, mistakes_per_100: 4.1, accuracy: 69.8 },
    { band: '25–50%', moves: 9800, blunders_per_100: 2.1, mistakes_per_100: 3.0, accuracy: 74.5 },
    { band: '≥50%', moves: 14100, blunders_per_100: 1.2, mistakes_per_100: 1.9, accuracy: 80.2 },
  ],
  time_use: Array.from({ length: 50 }, (_, i) => ({ move: i + 1, avg_move_time: i < 8 ? 2 + i * 0.5 : 6 + 10 * Math.exp(-((i - 18) ** 2) / 120), avg_clock_pct: 100 - i * 1.7 })),
  flag: { losses_on_time: 58, wins_on_time: 41, loss_on_time_pct: 0.13 },
  by_phase: {
    opening: { avg_move_time: 3.4, time_share: 0.18 },
    middlegame: { avg_move_time: 11.2, time_share: 0.58 },
    endgame: { avg_move_time: 7.9, time_share: 0.24 },
  },
}

const minedMistakes = detailed.moves
  .filter((m) => m.judgement && m.judgement !== 'inaccuracy')
  .map((m) => ({
    _id: `${MOCK_GAME_ID}:${m.ply}`,
    game_id: MOCK_GAME_ID,
    ply: m.ply,
    player_id: m.color === 'white' ? MOCK_PLAYER_ID : 'chesscom:opp',
    color: m.color,
    end_time: detailed.game.end_time,
    time_class: 'rapid',
    fen_before: m.fen_before,
    played_uci: m.uci,
    played_san: m.san,
    best_uci: m.best_uci,
    loss: m.loss,
    judgement: m.judgement,
    phase: m.phase,
    clock_pct: m.clock_pct,
    opening_family: 'Pirc Defense',
    endgame_type: null,
    kind: m.ply % 3 === 0 ? 'positional' : m.ply % 2 ? 'missed_tactic' : 'allowed_tactic',
    motifs: m.motifs,
  }))

const tactics = {
  awareness: 0.58,
  luck: 0.34,
  missed_per_100: 2.3,
  allowed_per_100: 3.1,
  by_motif: [
    { motif: 'fork', missed: 41, allowed: 36 },
    { motif: 'hangingPiece', missed: 30, allowed: 52 },
    { motif: 'pin', missed: 22, allowed: 18 },
    { motif: 'discoveredAttack', missed: 14, allowed: 11 },
    { motif: 'backRankMate', missed: 6, allowed: 13 },
    { motif: 'skewer', missed: 9, allowed: 7 },
    { motif: 'deflection', missed: 8, allowed: 5 },
    { motif: 'mateIn2', missed: 7, allowed: 9 },
  ],
  examples: minedMistakes.slice(0, 4).map((m) => ({ ...m, mistake_id: m._id })),
}

const weaknesses = {
  items: [
    {
      id: 'motif:hangingPiece',
      kind: 'motif',
      key: 'hangingPiece',
      title: 'Leaving pieces hanging',
      description: 'You leave a piece undefended about once every 4 games, usually in the middlegame with under 25% of your clock.',
      priority: 9.1,
      frequency: 26.3,
      avg_win_lost: 31.5,
      sample: 82,
      confidence: 'high',
      drill: { type: 'own_puzzles', motif: 'hangingPiece' },
      examples: [ex(0, 48), ex(4, 31)],
    },
    {
      id: 'time:low_clock',
      kind: 'time',
      key: 'low_clock',
      title: 'Blunders when short of time',
      description: 'Your blunder rate is 8× higher below 5% of your clock than above 50%.',
      priority: 7.4,
      frequency: 18.0,
      avg_win_lost: 27.0,
      sample: 140,
      confidence: 0.9,
      drill: { type: 'themed_puzzles', theme: 'short', label: 'Fast Lichess puzzles' },
      examples: [ex(9, 70)],
    },
    {
      id: 'endgame:rook',
      kind: 'endgame',
      key: 'rook',
      title: 'Converting rook endgames',
      description: 'You convert 66% of winning rook endgames; players at your level convert about 78%.',
      priority: 6.2,
      frequency: 12.4,
      avg_win_lost: 22.1,
      sample: 58,
      confidence: 'medium',
      drill: { type: 'themed_puzzles', theme: 'rookEndgame' },
      examples: [ex(3, 71)],
    },
    {
      id: 'opening:caro',
      kind: 'opening',
      key: 'Caro-Kann Defense',
      title: 'Caro-Kann as White: Advance Variation',
      priority: 4.3,
      frequency: 6.2,
      avg_win_lost: 12.5,
      sample: 31,
      confidence: 'low',
      drill: { type: 'opening_line' },
      examples: [],
    },
  ],
}

const plan = {
  week: '2026-W40',
  items: [
    {
      id: 'motif:hangingPiece',
      title: 'Stop leaving pieces hanging',
      why: 'Your most costly leak: about 31% win chance lost each time.',
      tasks: [
        { id: 'srs', type: 'own_puzzles', motif: 'hangingPiece', label: 'Review your hanging-piece positions', quota: 10 },
        { id: 'themed', type: 'themed_puzzles', theme: 'hangingPiece', label: 'Lichess hanging-piece puzzles', quota: 10 },
      ],
    },
    {
      id: 'time:low_clock',
      title: 'Manage your clock',
      why: 'Keep at least 25% of your time by move 15.',
      tasks: [
        { id: 'fast', type: 'themed_puzzles', theme: 'short', label: 'Timed short puzzles', quota: 15 },
        { id: 'review', type: 'review_games', label: 'Review 1 game you lost on time', quota: 1 },
      ],
    },
    {
      id: 'endgame:rook',
      title: 'Rook endgame technique',
      tasks: [
        { id: 'lucena', type: 'endgame_drill', url: 'https://lichess.org/practice', label: 'Lichess Practice: rook endgames', quota: 1 },
        { id: 'rook', type: 'themed_puzzles', theme: 'rookEndgame', label: 'Rook endgame puzzles', quota: 5 },
      ],
    },
  ],
}

// Practice cards: real positions from the fixture game, solutions computed with chess.js.
function firstLegal(fen, avoid) {
  const g = new Chess(fen)
  const ms = g.moves({ verbose: true })
  const m = ms.find((x) => x.lan !== avoid && (x.captured || x.san.includes('+'))) ?? ms.find((x) => x.lan !== avoid) ?? ms[0]
  return m ? m.lan : null
}

const cards = minedMistakes.slice(0, 6).map((m, i) => {
  const mode = i % 2 === 0 ? 'unique' : 'retry'
  const solution = [m.best_uci]
  if (mode === 'unique') {
    const g = new Chess(m.fen_before)
    g.move({ from: m.best_uci.slice(0, 2), to: m.best_uci.slice(2, 4), promotion: m.best_uci[4] || 'q' })
    const reply = firstLegal(g.fen())
    if (reply && !g.isGameOver()) {
      g.move({ from: reply.slice(0, 2), to: reply.slice(2, 4), promotion: reply[4] || 'q' })
      const third = firstLegal(g.fen())
      if (third) solution.push(reply, third)
    }
  }
  return {
    card: {
      mistake_id: m._id,
      start_fen: m.fen_before,
      mode,
      color: m.color,
      motifs: m.motifs,
      phase: m.phase,
      opening_family: m.opening_family,
      game_id: m.game_id,
      ply: m.ply,
      played_san: m.played_san,
      due: '2026-10-02T08:00:00Z',
      is_new: i > 2,
    },
    solution,
  }
})

// ------------------------------------------------------------------ router

function requireAuth() {
  if (!state.loggedIn) throw new MockError('Not logged in', 401)
}

const routes = [
  ['POST', /^\/api\/auth\/chesscom\/start$/, ({ body }) => {
    if (!body?.username) throw new MockError('username is required', 400)
    state.pendingCode = `CM-${Math.random().toString(36).slice(2, 8).toUpperCase()}`
    return { code: state.pendingCode, expires_at: new Date(Date.now() + 15 * 60000).toISOString(), instructions: 'Mock mode: any username verifies.' }
  }],
  ['POST', /^\/api\/auth\/chesscom\/verify$/, ({ body }) => {
    state.loggedIn = true
    setHistory(body)
    return { user: me() }
  }],
  ['POST', /^\/api\/auth\/dev-login$/, ({ body }) => {
    state.loggedIn = true
    setHistory(body)
    return { user: me() }
  }],
  ['POST', /^\/api\/auth\/logout$/, () => {
    state.loggedIn = false
    return { ok: true }
  }],
  ['GET', /^\/api\/me$/, () => (requireAuth(), me())],
  ['POST', /^\/api\/sync$/, ({ body }) => {
    requireAuth()
    setHistory(body)
    return { queued: [MOCK_PLAYER_ID] }
  }],
  ['GET', /^\/api\/sync\/status$/, () => {
    requireAuth()
    // Scripted run: importing at ~10 games/s, analysis at ~1 game/s from 6 s, then a short "finishing" phase.
    const elapsed = (Date.now() - state.runStartedAt) / 1000
    const total = state.maxGames
    const imported = Math.min(total, Math.round(elapsed * 10))
    const analysed = Math.max(0, Math.min(total, Math.round(elapsed - 6)))
    const pending = imported - analysed
    const stage = elapsed < 6 ? 'importing' : pending > 0 ? 'analysing' : elapsed < total + 10 ? 'finishing' : 'done'
    const recent = allGames.slice(0, Math.min(5, analysed)).map((g) => ({ ...g, analysed_at: new Date().toISOString() }))
    const current = stage === 'analysing' ? [allGames[Math.min(allGames.length - 1, analysed)]] : []
    return {
      players: [
        {
          player_id: MOCK_PLAYER_ID, status: stage === 'importing' ? 'running' : 'idle', stage,
          games_total: total, imported, analysed, skipped: 0, failed: 0, pending,
          eta_seconds: pending, rate_per_min: analysed ? 60 : null,
          import_progress: stage === 'importing' ? { months_done: Math.ceil(elapsed), months_total: 6, games: imported } : null,
          current, recent, background: { mining: stage === 'finishing' ? 3 : 0, stats: 0 },
          workers_active: 1, worker_missing: false, max_games: state.maxGames, max_games_chosen: true,
        },
        { player_id: ALT_PLAYER_ID, status: 'idle', stage: 'done', games_total: 120, imported: 120, analysed: 120,
          pending: 0, eta_seconds: 0, current: [], recent: [], background: { mining: 0, stats: 0 } },
      ],
    }
  }],
  ['GET', /^\/api\/games$/, ({ params }) => {
    requireAuth()
    let items = allGames
    if (params.time_class) items = items.filter((g) => g.time_class === params.time_class)
    if (params.result) items = items.filter((g) => g.result === params.result)
    if (params.color) items = items.filter((g) => g.color === params.color)
    if (params.opening) items = items.filter((g) => g.opening.name.toLowerCase().includes(String(params.opening).toLowerCase()))
    const page = Number(params.page) || 1
    const size = Number(params.page_size) || 25
    return { items: items.slice((page - 1) * size, page * size), total: items.length, page, page_size: size }
  }],
  ['GET', /^\/api\/games\/([^/]+)$/, (_, [, rawId]) => {
    requireAuth()
    const id = decodeURIComponent(rawId)
    const item = allGames.find((g) => g.id === id)
    if (!item) throw new MockError('Game not found', 404)
    if (id === MOCK_GAME_ID || !item.analysed) {
      return id === MOCK_GAME_ID
        ? { game: detailed.game, analysis: detailed.analysis, moves: detailed.moves }
        : { game: { ...detailed.game, ...item, white: detailed.game.white, black: detailed.game.black }, analysis: null, moves: null }
    }
    // Other analysed games reuse the fixture moves with their own header.
    return { game: { ...detailed.game, ...item }, analysis: detailed.analysis, moves: detailed.moves }
  }],
  ['GET', /^\/api\/stats\/overview$/, () => (requireAuth(), overview)],
  ['GET', /^\/api\/stats\/openings$/, ({ params }) => {
    requireAuth()
    const color = params.color === 'black' ? 'black' : 'white'
    return { color, level: params.level, items: params.level === 'variation' ? openingsVariations(color) : openingsFamilies(color) }
  }],
  ['GET', /^\/api\/stats\/phases$/, () => (requireAuth(), phases)],
  ['GET', /^\/api\/stats\/endgames$/, () => (requireAuth(), endgames)],
  ['GET', /^\/api\/stats\/time$/, () => (requireAuth(), time)],
  ['GET', /^\/api\/stats\/tactics$/, () => (requireAuth(), tactics)],
  ['GET', /^\/api\/weaknesses$/, () => (requireAuth(), weaknesses)],
  ['GET', /^\/api\/plan$/, () => (requireAuth(), plan)],
  ['GET', /^\/api\/practice\/next$/, () => (requireAuth(), { cards: cards.map((c) => c.card) })],
  ['GET', /^\/api\/practice\/stats$/, () => {
    requireAuth()
    return { due_now: 7, new_available: 5, reviewed_today: state.reviewedToday, streak_days: 4, retention: 0.86 }
  }],
  ['GET', /^\/api\/practice\/hint\/(.+)$/, (_, [, rawId]) => {
    requireAuth()
    const c = cards.find((x) => x.card.mistake_id === decodeURIComponent(rawId))
    if (!c) throw new MockError('Card not found', 404)
    const sq = c.solution[0].slice(0, 2)
    const piece = new Chess(c.card.start_fen).get(sq)?.type ?? 'p'
    return { hint: { from_square: sq, piece } }
  }],
  ['POST', /^\/api\/practice\/(.+)\/answer$/, ({ body }, [, rawId]) => {
    requireAuth()
    const c = cards.find((x) => x.card.mistake_id === decodeURIComponent(rawId))
    if (!c) throw new MockError('Card not found', 404)
    const userMoves = body?.moves ?? []
    const k = userMoves.length - 1
    const expected = c.solution[k * 2]
    const nextDue = new Date(Date.now() + 3 * 86400000).toISOString()
    if (userMoves[k] !== expected) {
      state.reviewedToday++
      return { correct: false, done: true, solution: c.solution, rating: 1, next_due: new Date(Date.now() + 600000).toISOString() }
    }
    const reply = c.solution[k * 2 + 1]
    if (c.card.mode === 'unique' && reply && c.solution[k * 2 + 2]) {
      return { correct: true, done: false, expected_reply: reply }
    }
    state.reviewedToday++
    return { correct: true, done: true, solution: c.solution, rating: body?.hint_used ? 2 : 3, next_due: nextDue }
  }],
  ['POST', /^\/api\/practice\/(.+)\/suspend$/, () => (requireAuth(), { ok: true })],
  ['GET', /^\/api\/mistakes$/, ({ params }) => {
    requireAuth()
    let items = minedMistakes
    if (params.kind) items = items.filter((m) => m.kind === params.kind)
    if (params.phase) items = items.filter((m) => m.phase === params.phase)
    if (params.motif) items = items.filter((m) => m.motifs.includes(params.motif))
    return { items, total: items.length }
  }],
]

export function installMock() {
  console.info('[ChessMetrics] VITE_MOCK=1: serving fixture data from src/api/mock')
  setMockHandler(async (req) => {
    await delay(120 + Math.random() * 200)
    for (const [method, re, handler] of routes) {
      if (method !== req.method) continue
      const match = req.path.match(re)
      if (match) return structuredClone(handler(req, match))
    }
    throw new MockError(`Mock: no route for ${req.method} ${req.path}`, 404)
  })
}
