import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import Board from '../components/chess/Board.jsx'
import PlayerResearch from './PlayerResearch.jsx'
import useMoveInput from '../components/analysis/useMoveInput.js'
import { params, playMoveLabel } from './prepLabels.js'

function Trainer({ request, study, deadline, puzzle, done, act, opponent }) {
  const [feedback, setFeedback] = useState(''),
    [locked, setLocked] = useState(false)
  const card = useQuery({
    queryKey: [request.base, 'due', study, deadline, opponent],
    queryFn: () =>
      request(
        'studies/' + study + '/practice?' + params({ deadline, opponent })
      ),
    enabled: !puzzle && !!study,
    refetchOnWindowFocus: false,
  })
  const item = puzzle || card.data
  async function grade(move) {
    if (locked) return
    setLocked(true)
    try {
      const result = puzzle
        ? { correct: move === puzzle.answer, answer: puzzle.answer }
        : await request('studies/' + study + '/practice', {
            body: { fen: item.fen, move },
          })
      setFeedback(
        (result.correct ? 'Correct · ' : 'Review · ') +
          playMoveLabel(item.fen, result.answer) +
          (result.due
            ? ' · Next review ' + new Date(result.due).toLocaleString()
            : '')
      )
    } catch (e) {
      setLocked(false)
      throw e
    }
  }
  const input = useMoveInput(
    item?.fen,
    (move) => {
      act(() => grade(move))
      return true
    },
    { enabled: !!item && !locked }
  )
  return (
    <div className="wb-drill">
      <h2>{puzzle ? 'Position drill' : 'Repertoire recall'}</h2>
      {item ? (
        <>
          <Board
            fen={item.fen}
            orientation={item.fen.split(' ')[1] === 'b' ? 'black' : 'white'}
            {...input}
          />
          <p>{feedback || 'Play your move.'}</p>
          <button disabled={locked} onClick={() => act(() => grade(''))}>
            Reveal answer
          </button>
          {!puzzle && locked && (
            <button
              onClick={() =>
                act(async () => {
                  await card.refetch()
                  setFeedback('')
                  setLocked(false)
                })
              }
            >
              Next position
            </button>
          )}
        </>
      ) : (
        <p>
          {card.error?.message ||
            (card.isPending ? 'Loading…' : 'No positions due.')}
        </p>
      )}
      <button onClick={done}>Close drill</button>
    </div>
  )
}

export default function Preparation({
  request,
  revision,
  refresh,
  act,
  openPosition,
  openChapter,
  openReport,
  findGames,
  initialPlayer,
}) {
  const [player, setPlayer] = useState(initialPlayer || ''),
    [target, setTarget] = useState(initialPlayer || '')
  const [provider, setProvider] = useState('chesscom'),
    [limit, setLimit] = useState(200),
    [study, setStudy] = useState('')
  const [training, setTraining] = useState(false),
    [puzzle, setPuzzle] = useState(null),
    [deadline, setDeadline] = useState('')
  const [job, setJob] = useState(''),
    [eco, setEco] = useState(''),
    [event, setEvent] = useState(''),
    [entrants, setEntrants] = useState('')
  const [eventUrl, setEventUrl] = useState('')
  const studies = useQuery({
    queryKey: [request.base, 'repertoires', revision],
    queryFn: () => request('studies'),
  })
  const dossier = useQuery({
    queryKey: [request.base, 'dossier', target, revision],
    queryFn: () => request('dossier?' + params({ player: target })),
    enabled: !!target,
  })
  const report = useQuery({
    queryKey: [request.base, 'prep-report', study, target, revision],
    queryFn: () =>
      request('studies/' + study + '/report?' + params({ opponent: target })),
    enabled: !!study,
  })
  const progress = useQuery({
    queryKey: [request.base, 'job', job],
    queryFn: () => request('jobs/' + job),
    enabled: !!job,
    refetchInterval: (q) =>
      ['Queued', 'Analysing'].includes(q.state.data?.state) ? 1500 : false,
  })
  const weaknesses = useQuery({
    queryKey: [
      request.base,
      'weakness',
      study,
      target,
      progress.data?.state,
      revision,
    ],
    queryFn: () => request('weaknesses?' + params({ player: target, study })),
    enabled: !!target,
  })
  const events = useQuery({
    queryKey: [request.base, 'events', revision],
    queryFn: () => request('events'),
  })
  const choose = (p) => {
    setPlayer(p)
    setTarget(p)
  }
  const start = (mode) =>
    act(async () => {
      const r = await request('jobs', {
        body: { mode, player: target, study: +study, limit },
      })
      setJob(r.job)
    })
  return (
    <section>
      <header className="wb-heading">
        <div>
          <small>PREPARATION</small>
          <h1>{target || 'Opponent dossier'}</h1>
        </div>
        <button onClick={() => window.print()}>Print prep sheet</button>
      </header>
      <article className="wb-print-sheet">
        <h1>{target || 'Preparation sheet'}</h1>
        <p>
          {deadline} ·{' '}
          {studies.data?.find((s) => String(s.id) === study)?.title}
        </p>
        <h2>Likely lines</h2>
        {report.data?.paths.slice(0, 6).map((p, i) => (
          <p key={i}>
            <b>{Math.round(p.probability * 100)}%</b> {p.line} · {p.reason}
          </p>
        ))}
        <h2>Repertoire gaps</h2>
        {report.data?.holes.slice(0, 4).map((p, i) => (
          <p key={i}>
            {p.san} · {p.games} games {p.comment}
          </p>
        ))}
        <h2>Clock and phase</h2>
        {weaknesses.data?.metrics?.slice(0, 4).map((m, i) => (
          <p key={i}>
            {m.phase} · {m.time_band} · {m.accuracy}% accuracy over {m.moves}{' '}
            moves
          </p>
        ))}
      </article>
      <PlayerResearch
        {...{ request, target, findGames, act, refresh, revision }}
        drill={setPuzzle}
      />
      <div className="wb-filters">
        <input
          aria-label="Opponent username"
          placeholder="Opponent username"
          value={player}
          onChange={(e) => setPlayer(e.target.value)}
        />
        <button disabled={!player.trim()} onClick={() => choose(player.trim())}>
          Open dossier
        </button>
        <select
          aria-label="Platform"
          value={provider}
          onChange={(e) => setProvider(e.target.value)}
        >
          <option value="chesscom">Chess.com</option>
          <option value="lichess">Lichess</option>
        </select>
        <label>
          Recent games
          <input
            type="number"
            min="1"
            max="10000"
            value={limit}
            onChange={(e) => setLimit(+e.target.value)}
          />
        </label>
        <button
          disabled={!player.trim()}
          onClick={() =>
            act(async () => {
              const p = player.trim()
              const r = await request('scout', {
                body: { provider, player: p, limit },
              })
              choose(p)
              refresh()
              return (
                r.imported +
                ' imported, ' +
                r.duplicates +
                ' already in library'
              )
            })
          }
        >
          Scout online
        </button>
      </div>
      {target && (
        <>
          <h2>Opening results</h2>
          <div className="wb-two">
            {['white', 'black'].map((side) => (
              <div key={side}>
                <h3>As {side}</h3>
                <table>
                  <thead>
                    <tr>
                      <th>ECO</th>
                      <th>Games</th>
                      <th>Score</th>
                      <th>Latest</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dossier.data?.[side]?.map((r) => (
                      <tr key={r.eco}>
                        <td>
                          <button
                            onClick={() =>
                              findGames({ [side]: target, eco: r.eco })
                            }
                          >
                            {r.eco || 'Unknown'}
                          </button>
                        </td>
                        <td>{r.games}</td>
                        <td>
                          {Math.round(((r.wins + r.draws / 2) * 100) / r.games)}
                          %
                        </td>
                        <td>{r.latest}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
          <button onClick={() => start('opponent')}>
            Analyse recent games
          </button>
        </>
      )}
      <h2>Repertoire</h2>
      <div className="wb-filters">
        <select
          aria-label="Repertoire"
          value={study}
          onChange={(e) => {
            setStudy(e.target.value)
            setTraining(false)
          }}
        >
          <option value="">Choose repertoire</option>
          {studies.data
            ?.filter((s) => ['white', 'black'].includes(s.kind))
            .map((s) => (
              <option key={s.id} value={s.id}>
                {s.title} · {s.kind}
              </option>
            ))}
        </select>
        <label>
          Game date
          <input
            type="date"
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
          />
        </label>
        <button
          disabled={!study}
          onClick={() => {
            setPuzzle(null)
            setTraining(true)
          }}
        >
          Train
        </button>
        <button disabled={!study} onClick={() => start('health')}>
          Engine health check
        </button>
      </div>
      <div className="wb-filters">
        {['white', 'black'].map((side) => (
          <button
            disabled={!player.trim()}
            key={side}
            onClick={() =>
              act(async () => {
                const ch = await request(
                  'starter?' + params({ player: player.trim(), side })
                )
                openChapter(ch, side)
              })
            }
          >
            Build {side} repertoire from {player || 'player'}
          </button>
        ))}
      </div>
      {progress.data && (
        <p role="status">
          {progress.data.state} · {progress.data.completed}/
          {progress.data.total} {progress.data.error}
          {progress.data.result?.slice(0, 20).map((r) => (
            <button key={r.fen} onClick={() => openPosition(r.fen)}>
              Review {r.score} cp
            </button>
          ))}
        </p>
      )}
      {(training || puzzle) && (
        <Trainer
          key={study + deadline + target + (puzzle?.fen || '')}
          {...{ request, study, deadline, puzzle, act }}
          opponent={target}
          done={() => {
            setTraining(false)
            setPuzzle(null)
          }}
        />
      )}
      {report.data && (
        <>
          {[
            ['paths', 'Likely lines'],
            ['holes', 'Coverage gaps'],
            ['branches', 'Repertoire performance'],
            ['deviations', 'Alternative moves in games'],
          ].map(([key, title]) => (
            <details open={key === 'paths' || key === 'holes'} key={key}>
              <summary>
                {title} ({report.data[key].length})
              </summary>
              {report.data[key].slice(0, 30).map((r, i) => (
                <div className="wb-report" key={i}>
                  <button onClick={() => openReport(study, r)}>
                    {r.line || r.san || 'Start position'}
                  </button>
                  <span>
                    {r.reason ||
                      r.games +
                        ' games · +' +
                        r.white +
                        ' =' +
                        r.draws +
                        ' −' +
                        r.black}{' '}
                    · {Math.round(100 * (r.probability ?? r.frequency))}%
                  </span>
                  {r.comment && <small>{r.comment}</small>}
                  {r.loss!=null && <small>{r.loss} cp average loss · {r.accuracy}% accuracy</small>}
                  {r.move && <button onClick={()=>findGames({fen:r.fen,move:r.move})}>Matching games</button>}
                </div>
              ))}
            </details>
          ))}
        </>
      )}
      {target && (
        <>
          <h2>Missed moves</h2>
          <p>
            {Object.entries(weaknesses.data?.phases || {})
              .map(([k, v]) => k + ' ' + v)
              .join(' · ') || 'Analyse games to find positions to drill.'}
          </p>
          {weaknesses.data?.metrics?.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>Phase</th>
                  <th>Clock</th>
                  <th>Moves</th>
                  <th>Accuracy</th>
                </tr>
              </thead>
              <tbody>
                {weaknesses.data.metrics.map((m, i) => (
                  <tr key={i}>
                    <td>{m.ending || m.phase}</td>
                    <td>{m.time_band}</td>
                    <td>{m.moves}</td>
                    <td>{m.accuracy}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <input
            aria-label="Puzzle opening"
            placeholder="Filter by ECO"
            value={eco}
            onChange={(e) => setEco(e.target.value)}
          />
          {weaknesses.data?.puzzles
            ?.filter((p) => !eco || p.eco?.startsWith(eco.toUpperCase()))
            .slice(0, 20)
            .map((p) => (
              <button
                key={p.game + '-' + p.ply}
                onClick={() => {
                  setPuzzle(p.punish || { fen: p.fen, answer: p.best })
                  setTraining(false)
                }}
              >
                {p.eco} · ply {p.ply + 1} · {p.loss} cp
              </button>
            ))}
        </>
      )}
      <details>
        <summary>Events and pairings</summary>
        <div className="wb-filters">
          <input
            placeholder="Tournament"
            value={event}
            onChange={(e) => setEvent(e.target.value)}
          />
          <input
            placeholder="Entrants, comma separated"
            value={entrants}
            onChange={(e) => setEntrants(e.target.value)}
          />
          <input
            placeholder="Tournament URL"
            value={eventUrl}
            onChange={(e) => setEventUrl(e.target.value)}
          />
          <button
            disabled={!eventUrl}
            onClick={() =>
              act(async () => {
                const r = await request('entrants', { body: { url: eventUrl } })
                setEntrants(r.players.join(', '))
                setProvider(r.provider)
              })
            }
          >
            Load entrants
          </button>
          <button
            disabled={!entrants.trim()}
            onClick={() =>
              act(async () => {
                for (const p of entrants
                  .split(',')
                  .map((x) => x.trim())
                  .filter(Boolean)) {
                  await request('scout', {
                    body: { provider, player: p, limit },
                  })
                }
                refresh()
                return 'Entrant games imported'
              })
            }
          >
            Scout entrants
          </button>
          <button
            disabled={!event || !entrants}
            onClick={() =>
              act(async () => {
                await request('events', {
                  body: {
                    title: event,
                    date: deadline,
                    players: entrants
                      .split(',')
                      .map((p) => p.trim())
                      .filter(Boolean),
                  },
                })
                refresh()
                setEvent('')
                setEntrants('')
              })
            }
          >
            Save event
          </button>
        </div>
        {events.data?.map((e) => (
          <p key={e.id}>
            <b>{e.title}</b> {e.date}{' '}
            {e.players.map((p, i) => (
              <button key={i} onClick={() => choose(p)}>
                {p}
              </button>
            ))}
          </p>
        ))}
      </details>
      {[studies, dossier, report, progress, weaknesses, events]
        .filter((q) => q.error)
        .map((q, i) => (
          <p role="alert" key={i}>
            {q.error.message}
          </p>
        ))}
    </section>
  )
}
