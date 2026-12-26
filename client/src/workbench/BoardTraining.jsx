import { useState } from 'react'
import { Chess } from 'chess.js'
import Board from '../components/chess/Board.jsx'
import useMoveInput from '../components/analysis/useMoveInput.js'
import { params } from './data.js'

export default function BoardTraining({ request, nodes, start, mode, close }) {
  const [fen, setFen] = useState(nodes[start].fen),
    [cursor, setCursor] = useState(start)
  const [strength, setStrength] = useState(10),
    [thinking, setThinking] = useState(false),
    [feedback, setFeedback] = useState('')
  const [finished, setFinished] = useState(false)
  const side = nodes[start].fen.split(' ')[1] === 'w' ? 'white' : 'black'
  async function play(uci) {
    setThinking(true)
    try {
      const board = new Chess(fen)
      const attempt = board.move(uci)
      if (mode === 'Replay') {
        const expected = nodes.find((n) => n.parent === cursor)
        if (!expected) {
          setFinished(true)
          setFeedback('End of line')
          return
        }
        const correct = expected.uci === uci
        const next = nodes.indexOf(expected)
        const reply = nodes.find((n) => n.parent === next)
        const destination = reply || expected
        setCursor(nodes.indexOf(destination))
        setFen(destination.fen)
        setFeedback(
          (correct ? 'Correct' : 'Recorded move: ' + expected.san) +
            (reply ? ' · ' + reply.san : '')
        )
        if (!nodes.some((n) => n.parent === nodes.indexOf(destination)))
          setFinished(true)
        return
      }
      if (mode === 'Tablebase') {
        const ref = await request(
          'online?' + params({ source: 'tablebase', fen })
        )
        const candidate = ref.moves.find((m) => m.uci === uci)
        if (candidate?.category !== ref.moves[0]?.category) {
          setFeedback('Try again. This move changes the tablebase outcome.')
          return
        }
      }
      if (board.isGameOver()) {
        setFen(board.fen())
        setFinished(true)
        setFeedback('Game over')
        return
      }
      let reply
      if (mode === 'Tablebase') {
        const ref = await request(
          'online?' + params({ source: 'tablebase', fen: board.fen() })
        )
        reply = ref.moves[0]?.uci
      } else {
        const result = await request('engine', {
          body: {
            job: crypto.randomUUID(),
            fen: board.fen(),
            strength,
            depth: 12,
            seconds: 1,
            lines: 1,
          },
        })
        reply = result.lines[0]?.pv[0]
      }
      const response = reply && board.move(reply)
      setFen(board.fen())
      setFeedback(attempt.san + ' · ' + (response?.san || 'Game over'))
      if (board.isGameOver() || !reply) setFinished(true)
    } catch (e) {
      setFeedback(e.message)
    } finally {
      setThinking(false)
    }
  }
  const input = useMoveInput(
    fen,
    (move) => {
      play(move)
      return true
    },
    { enabled: !thinking && !finished }
  )
  return (
    <section className="wb-drill">
      <h2>
        {mode === 'Replay'
          ? 'Guess the move'
          : mode === 'Tablebase'
            ? 'Endgame drill'
            : 'Play Stockfish'}
      </h2>
      {mode === 'Play' && (
        <label>
          Skill level
          <input
            type="number"
            value={strength}
            min="0"
            max="20"
            onChange={(e) => setStrength(+e.target.value)}
          />
        </label>
      )}
      <Board fen={fen} {...input} orientation={side} />
      <p role="status">
        {thinking ? 'Thinking…' : feedback || 'Play your move.'}
      </p>
      <button onClick={close}>Return to study</button>
    </section>
  )
}
