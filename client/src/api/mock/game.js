// Builds a realistic analysed game in the CONTRACTS.md shape (games + game_moves + analysis).
// The moves are a real 44-move game; the evaluations are hand-scripted, not engine output.
import { Chess } from 'chess.js'

const SAN =
  'e4 d6 d4 Nf6 Nc3 g6 Be3 Bg7 Qd2 c6 f3 b5 Nge2 Nbd7 Bh6 Bxh6 Qxh6 Bb7 a3 e5 O-O-O Qe7 Kb1 a6 Nc1 O-O-O ' +
  'Nb3 exd4 Rxd4 c5 Rd1 Nb6 g3 Kb8 Na5 Ba8 Bh3 d5 Qf4+ Ka7 Rhe1 d4 Nd5 Nbxd5 exd5 Qd6 Rxd4 cxd4 Re7+ Kb6 ' +
  'Qxd4+ Kxa5 b4+ Ka4 Qc3 Qxd5 Ra7 Bb7 Rxb7 Qc4 Qxf6 Kxa3 Qxa6+ Kxb4 c3+ Kxc3 Qa1+ Kd2 Qb2+ Kd1 Bf1 Rd2 ' +
  'Rd7 Rxd7 Bxc4 bxc4 Qxh8 Rd3 Qa8 c3 Qa4+ Ke1 f4 f5 Kc1 Rd2 Qa7'

// White-POV centipawns after given plies; linearly interpolated in between.
const CP_KEYS = [
  [0, 25], [14, 40], [24, 55], [30, 45], [38, 80], [39, -180], [40, -150], [46, -60],
  [47, 160], [48, 520], [56, 420], [57, 30], [58, 350], [61, 150], [62, 900],
  [71, 250], [72, 99991], [73, 99992], [74, 99993], [75, 99994], [76, 900], [87, 950],
]
const BRILLIANT = new Set([47])
const GREAT = new Set([73])

function cpAt(ply) {
  for (let i = 0; i < CP_KEYS.length - 1; i++) {
    const [p0, c0] = CP_KEYS[i]
    const [p1, c1] = CP_KEYS[i + 1]
    if (ply >= p0 && ply <= p1) {
      if (ply === p1) return c1
      if (Math.abs(c0) >= 90000 || Math.abs(c1) >= 90000) return c0
      const wiggle = ((ply * 37) % 13) - 6 // deterministic noise
      return Math.round(c0 + ((c1 - c0) * (ply - p0)) / (p1 - p0) + wiggle)
    }
  }
  return CP_KEYS[CP_KEYS.length - 1][1]
}

const winFromCp = (cp) => 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * Math.max(-1000, Math.min(1000, cp)))) - 1)
const accFromLoss = (loss) => Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * loss) - 3.1669))
const r1 = (x) => Math.round(x * 10) / 10

function labelFor(ply, loss, legalCount, prevJudgement) {
  if (ply <= 14) return 'book'
  if (legalCount === 1) return 'forced'
  if (BRILLIANT.has(ply)) return 'brilliant'
  if (GREAT.has(ply)) return 'great'
  if (loss >= 30) return 'blunder'
  if (loss >= 20) return prevJudgement ? 'miss' : 'mistake'
  if (loss >= 10) return 'inaccuracy'
  if (loss <= 1) return 'best'
  if (loss <= 3) return 'excellent'
  return 'good'
}

const judgementFor = (loss) => (loss >= 30 ? 'blunder' : loss >= 20 ? 'mistake' : loss >= 10 ? 'inaccuracy' : null)

export const MOCK_GAME_ID = 'chesscom:00000000-mock-4f1d-9d8e-000000000001'
export const MOCK_PLAYER_ID = 'chesscom:mock-player-uuid'

export function buildMockGame(gameId = MOCK_GAME_ID) {
  const g = new Chess()
  const moves = []
  let prevJudgement = null
  let clock = { white: 600, black: 600 }
  SAN.split(' ').forEach((san, i) => {
    const ply = i + 1
    const color = ply % 2 ? 'white' : 'black'
    const fenBefore = g.fen()
    const legal = g.moves({ verbose: true })
    const m = g.move(san)
    const cpBefore = cpAt(ply - 1)
    const cpAfter = cpAt(ply)
    const wb = color === 'white' ? winFromCp(cpBefore) : 100 - winFromCp(cpBefore)
    const wa = color === 'white' ? winFromCp(cpAfter) : 100 - winFromCp(cpAfter)
    const loss = Math.max(0, wb - wa)
    const label = labelFor(ply, loss, legal.length, prevJudgement)
    const judgement = judgementFor(loss)
    const alt = legal.find((x) => x.san !== m.san && (x.captured || x.san.includes('+'))) ?? legal.find((x) => x.san !== m.san)
    const bestUci = judgement && alt ? `${alt.from}${alt.to}${alt.promotion || ''}` : m.lan
    const moveTime = ply <= 14 ? 2 + (ply % 3) : 4 + ((ply * 17) % 23)
    clock[color] = Math.max(1, clock[color] - moveTime)
    moves.push({
      ply,
      color,
      san: m.san,
      uci: m.lan,
      piece: m.piece,
      is_capture: !!m.captured,
      is_check: m.san.includes('+') || m.san.includes('#'),
      is_castle: m.san.startsWith('O-O'),
      fen_before: fenBefore,
      best_uci: bestUci,
      cp_before: cpBefore,
      mate_before: null,
      cp_after: cpAfter,
      mate_after: Math.abs(cpAfter) >= 90000 ? 100000 - Math.abs(cpAfter) : null,
      win_before: r1(wb),
      win_after: r1(wa),
      loss: r1(loss),
      accuracy: r1(accFromLoss(loss)),
      judgement,
      label,
      phase: ply < 25 ? 'opening' : ply < 70 ? 'middlegame' : 'endgame',
      is_book: ply <= 14,
      clock_left: clock[color],
      move_time: moveTime,
      clock_pct: r1((clock[color] / 600) * 100),
      material_diff: 0,
      motifs: judgement ? (ply % 2 ? ['fork'] : ['hangingPiece', 'kingSafety']) : [],
    })
    prevJudgement = judgement
  })

  const avg = (xs) => (xs.length ? r1(xs.reduce((a, b) => a + b, 0) / xs.length) : null)
  const by = (color, phase) => moves.filter((m) => m.color === color && (!phase || m.phase === phase)).map((m) => m.accuracy)
  const counts = {}
  for (const color of ['white', 'black']) {
    counts[color] = { brilliant: 0, great: 0, best: 0, excellent: 0, good: 0, book: 0, forced: 0, inaccuracy: 0, mistake: 0, miss: 0, blunder: 0 }
    for (const m of moves) if (m.color === color) counts[color][m.label]++
  }

  const analysis = {
    version: 2,
    engine_id: 'mock',
    nodes: 0,
    plies: moves.length,
    analysed_at: '2026-09-30T12:00:00Z',
    accuracy: { white: avg(by('white')), black: avg(by('black')) },
    post_book_accuracy: { white: avg(by('white').slice(7)), black: avg(by('black').slice(7)) },
    phases: {
      middle_ply: 25,
      end_ply: 70,
      accuracy: Object.fromEntries(
        ['opening', 'middlegame', 'endgame'].map((p) => [p, { white: avg(by('white', p)), black: avg(by('black', p)) }]),
      ),
    },
    opening: { eco: 'B07', name: 'Pirc Defense: Byrne Variation', family: 'Pirc Defense', variation: 'Byrne Variation', subvariation: null, ply: 6, source: 'mock' },
    book_exit_ply: 15,
    left_book_by: 'white',
    eval_at_middlegame: 55,
    endgame: { type: 'queen_vs_rook', signature: 'KQPPPP-KRPP', start_ply: 70 },
    peaks: {
      white: { max_win: 99, min_win: 52, reached_winning: true, reached_losing: false },
      black: { max_win: 48, min_win: 1, reached_winning: false, reached_losing: true },
    },
    counts,
    key_moments: moves.filter((m) => m.judgement || m.label === 'brilliant' || m.label === 'great').map((m) => m.ply),
    mined: { white: true, black: true },
  }

  const game = {
    id: gameId,
    url: 'https://www.chess.com/game/live/0',
    end_time: '2026-09-30T11:40:00Z',
    time_class: 'rapid',
    time_control: '600',
    color: 'white',
    opponent: { username: 'opponent_demo', rating: 1532 },
    rating: 1548,
    result: 'win',
    termination: 'resign',
    accuracy: analysis.accuracy.white,
    opponent_accuracy: analysis.accuracy.black,
    opening: { name: analysis.opening.name, family: analysis.opening.family, eco: 'B07' },
    analysed: true,
    white: { player_id: MOCK_PLAYER_ID, username: 'demo_player', rating: 1548, result: 'win' },
    black: { player_id: 'chesscom:opp', username: 'opponent_demo', rating: 1532, result: 'resigned' },
    pgn: `[Event "Live Chess"]\n[White "demo_player"]\n[Black "opponent_demo"]\n[Result "1-0"]\n\n${SAN}`,
  }

  return { game, analysis, moves }
}
