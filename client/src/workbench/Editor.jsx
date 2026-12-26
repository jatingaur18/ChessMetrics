import { Fragment, useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Chess } from 'chess.js'
import Board from '../components/chess/Board.jsx'
import EvalBar from '../components/analysis/EvalBar.jsx'
import { terminalState, formatScore } from '../lib/engine.js'
import BoardTraining from './BoardTraining.jsx'
import useMoveInput from '../components/analysis/useMoveInput.js'
import {
  blank,
  children,
  download,
  extend,
  notation,
  params,
  reorder,
} from './data.js'

const symbols = {
  1: '!',
  2: '?',
  3: '!!',
  4: '??',
  5: '!?',
  6: '?!',
  10: '=',
  13: '∞',
  14: '⩲',
  15: '⩱',
  16: '±',
  17: '∓',
  18: '+-',
  19: '-+',
}
const colors = {
  G: '#17824acc',
  R: '#c53c36cc',
  B: '#297ac7cc',
  Y: '#cd9e19cc',
}
function shapes(comment) {
  const arrows = [],
    squares = {}
  for (const [, tag, list] of comment.matchAll(/\[%(cal|csl)\s+([^\]]+)\]/g)) {
    for (const shape of list.split(',')) {
      const square = shape.slice(1, 3),
        color = colors[shape[0]]
      if (tag === 'cal')
        arrows.push({ from: square, to: shape.slice(3, 5), color })
      else squares[square] = { backgroundColor: color }
    }
  }
  return { arrows, squares }
}

function Notation({ nodes, cursor, select }) {
  const kids = useMemo(() => children(nodes), [nodes])
  function line(first) {
    const moves = []
    let current = first
    while (current != null) {
      const id = current
      current = kids[id][0]
      const n = nodes[id],
        siblings = kids[n.parent]
      moves.push(
        <Fragment key={id}>
          <button
            className={cursor === id ? 'current' : ''}
            onClick={() => select(id)}
          >
            {notation(n)}
            {n.nags.map((x) => symbols[x] || '$' + x).join('')}
          </button>
          {n.comment && (
            <span className="wb-comment">
              {n.comment.replace(/\[%(cal|csl) [^\]]*\]/g, '')}
            </span>
          )}
          {siblings[0] === id &&
            siblings.slice(1).map((s) => (
              <span className="wb-variation" key={s}>
                ({line(s)})
              </span>
            ))}
        </Fragment>
      )
    }
    return moves
  }
  return (
    <div className="wb-notation">
      <button className={!cursor ? 'current' : ''} onClick={() => select(0)}>
        Start
      </button>
      {kids[0].length > 0 && line(kids[0][0])}
    </div>
  )
}

function useBoardEngine(fen, request, training) {
  const [enabled, setEnabled] = useState(true)
  const [depth, setDepth] = useState(18),
    [lines, setLines] = useState(3)
  const [seconds, setSeconds] = useState(15),
    [infinite, setInfinite] = useState(false)
  const [engine, setEngine] = useState('Stockfish'),
    [threat, setThreat] = useState(false)
  const [output, setOutput] = useState(null)
  const over = useMemo(() => terminalState(fen), [fen])
  const key = JSON.stringify([
    fen,
    depth,
    lines,
    seconds,
    infinite,
    engine,
    threat,
  ])
  useEffect(() => {
    if (!enabled || training || over) return
    const job = crypto.randomUUID()
    let live = true,
      poll,
      started = false
    const publish = (r) => {
      if (live && r) setOutput({ key, result: r })
    }
    const start = setTimeout(() => {
      started = true
      poll = setInterval(
        () =>
          request('engine/' + job)
            .then(publish)
            .catch(() => {}),
        350
      )
      request('engine', {
        body: { fen, job, depth, lines, seconds, infinite, engine, threat },
      })
        .then(publish)
        .catch((e) => {
          if (live) setOutput({ key, error: e.message })
        })
        .finally(() => clearInterval(poll))
    }, 150)
    return () => {
      live = false
      clearTimeout(start)
      clearInterval(poll)
      if (started)
        request('engine', { body: { stop: true, job } }).catch(() => {})
    }
  }, [
    enabled,
    training,
    over,
    key,
    request,
    fen,
    depth,
    lines,
    seconds,
    infinite,
    engine,
    threat,
  ])
  const result = output?.key === key ? output.result : null
  const line = result?.lines?.[0]
  const score = over?.score || (!threat && line?.evaluation) || null
  return {
    enabled,
    setEnabled,
    depth,
    setDepth,
    lines,
    setLines,
    seconds,
    setSeconds,
    infinite,
    setInfinite,
    engine,
    setEngine,
    threat,
    setThreat,
    result,
    error: output?.key === key && output.error,
    score,
    over,
  }
}

function Engine({ analysis, insert, act }) {
  const {
    enabled,
    setEnabled,
    depth,
    setDepth,
    lines,
    setLines,
    seconds,
    setSeconds,
    infinite,
    setInfinite,
    engine,
    setEngine,
    threat,
    setThreat,
    result,
    error,
  } = analysis
  return (
    <>
      <div className="wb-filters">
        <select
          aria-label="Engine"
          value={engine}
          onChange={(e) => setEngine(e.target.value)}
        >
          <option>Stockfish</option>
          <option>Secondary</option>
        </select>
        <label>
          Depth
          <input
            type="number"
            min="1"
            max="40"
            value={depth}
            onChange={(e) => setDepth(+e.target.value)}
          />
        </label>
        <label>
          Lines
          <input
            type="number"
            min="1"
            max="8"
            value={lines}
            onChange={(e) => setLines(+e.target.value)}
          />
        </label>
        <label>
          Seconds
          <input
            type="number"
            min="1"
            max="120"
            value={seconds}
            onChange={(e) => setSeconds(+e.target.value)}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={infinite}
            onChange={(e) => setInfinite(e.target.checked)}
          />
          Infinite
        </label>
        <label>
          <input
            type="checkbox"
            checked={threat}
            onChange={(e) => {
              setThreat(e.target.checked)
            }}
          />
          Threat
        </label>
        <button onClick={() => setEnabled(!enabled)}>
          {enabled ? 'Pause analysis' : 'Resume analysis'}
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {result &&
        result.lines.map((l, i) => (
          <button
            className="wb-pv"
            key={i}
            disabled={threat || !l.pv.length}
            onClick={() => act(() => insert(l.pv))}
          >
            <b>{l.score}</b>{' '}
            {extend([blank(result.fen).nodes[0]], 0, l.pv)
              .nodes.slice(1)
              .map((n) => n.san)
              .join(' ')}{' '}
            <small>
              {threat ? 'Threat' : 'Insert'} · d{l.depth}
            </small>
          </button>
        ))}
    </>
  )
}

function Notes({ request, fen, act }) {
  const q = useQuery({
    queryKey: ['notes', request.base, fen],
    queryFn: () => request('notes?' + params({ fen })),
  })
  const [draft, setDraft] = useState(null)
  return (
    <>
      <textarea
        aria-label="Position note"
        value={draft ?? q.data?.body ?? ''}
        onChange={(e) => setDraft(e.target.value)}
      />
      <button
        disabled={!q.isSuccess}
        onClick={() =>
          act(async () => {
            await request('notes', {
              body: { fen, body: draft ?? q.data.body },
            })
            await q.refetch()
          }, 'Position note saved')
        }
      >
        Save position note
      </button>
      {q.error?.message}
    </>
  )
}

function Reference({
  fen,
  request,
  filters,
  insert,
  findGames,
  source,
  setSource,
}) {
  const [player, setPlayer] = useState('')
  const [rating, setRating] = useState(1600)
  const prediction = useQuery({
    queryKey: [request.base, 'prediction', player, fen, rating],
    queryFn: () => request('prediction', { body: { player, rating, fen } }),
    enabled: false,
  })
  const remote = source !== 'Library'
  const query = remote
    ? params({ source, fen })
    : params({ ...filters, fen, move: '', match: 'position' })
  const q = useQuery({
    queryKey: [request.base, 'reference', String(query), source],
    queryFn: () => request((remote ? 'online?' : 'reference?') + query),
  })
  const rows = remote
    ? q.data?.moves?.map((m) => ({
        ...m,
        move: m.uci,
        draws: m.draws,
        games: m.white + m.draws + m.black,
      }))
    : q.data
  return (
    <>
      <select
        value={source}
        aria-label="Reference database"
        onChange={(e) => setSource(e.target.value)}
      >
        {['Library', 'masters', 'lichess', 'tablebase', 'cloud'].map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      {q.error && <p role="alert">{q.error.message}</p>}
      {q.isPending && <p>Looking up position…</p>}
      {source === 'cloud' ? (
        q.data?.pvs?.map((pv, i) => (
          <button key={i} onClick={() => insert(pv.moves.split(' '))}>
            {pv.cp ?? pv.mate} · {pv.moves}
          </button>
        ))
      ) : (
        <table>
          <thead>
            <tr>
              <th>Move</th>
              {source === 'tablebase' ? (
                <>
                  <th>Outcome</th>
                  <th>DTZ</th>
                </>
              ) : (
                <>
                  <th>Games</th>
                  <th>1–0</th>
                  <th>½</th>
                  <th>0–1</th>
                  {!remote && <th>Accuracy / loss</th>}
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {rows?.map((r) => (
              <tr key={r.move}>
                <td>
                  <button onClick={() => insert([r.move])}>
                    {r.san ||
                      extend(blank(fen).nodes, 0, [r.move]).nodes[1].san}
                  </button>
                </td>
                {source === 'tablebase' ? (
                  <>
                    <td>{r.category}</td>
                    <td>{r.dtz}</td>
                  </>
                ) : (
                  <>
                    <td>
                      {remote ? (
                        r.games
                      ) : (
                        <button onClick={() => findGames(fen, r.move)}>
                          {r.games}
                        </button>
                      )}
                    </td>
                    <td>{r.white}</td>
                    <td>{r.draws}</td>
                    <td>{r.black}</td>
                    {!remote && (
                      <td>
                        {r.accuracy == null
                          ? '—'
                          : r.accuracy + '% / ' + r.loss + ' cp'}
                      </td>
                    )}
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {q.isSuccess && rows?.length === 0 && (
        <p>No continuations in this source.</p>
      )}
      <button onClick={() => findGames(fen, '')}>Games at this position</button>
      <details>
        <summary>Predict opponent replies with Maia</summary>
        <label>
          Player
          <input value={player} onChange={(e) => setPlayer(e.target.value)} />
        </label>
        <label>
          Rating
          <input
            type="number"
            value={rating}
            onChange={(e) => setRating(+e.target.value)}
          />
        </label>
        <button
          disabled={!player || prediction.isFetching}
          onClick={() => prediction.refetch()}
        >
          Predict
        </button>
        {prediction.error?.message}
        {prediction.data?.moves.map((m) => (
          <button key={m.uci} onClick={() => insert([m.uci])}>
            {m.san} · {Math.round(m.weight * 100)}%
          </button>
        ))}
      </details>
    </>
  )
}

export default function Editor({
  request,
  doc,
  edit,
  chapterIndex,
  setChapter,
  cursor,
  setCursor,
  act,
  save,
  filters,
  findGames,
  addChapter,
}) {
  const ch = doc.chapters[chapterIndex],
    nodes = ch.nodes,
    node = nodes[cursor]
  const [flip, setFlip] = useState(false),
    [pane, setPane] = useState('Reference'),
    [source, setSource] = useState('Library')
  const [mode, setMode] = useState('Move'),
    [origin, setOrigin] = useState(''),
    [color, setColor] = useState('G'),
    [uci, setUci] = useState('')
  const [training, setTraining] = useState('')
  const analysis = useBoardEngine(node.fen, request, training)
  const [start, setStart] = useState('')
  function patch(c) {
    edit({
      ...doc,
      chapters: doc.chapters.map((old, i) =>
        i === chapterIndex ? { ...old, ...c } : old
      ),
    })
  }
  function updateNode(changes) {
    patch({
      nodes: nodes.map((n, i) => (i === cursor ? { ...n, ...changes } : n)),
    })
  }
  function apply(result) {
    patch({ nodes: result.nodes })
    setCursor(result.cursor)
  }
  function insert(moves) {
    apply(extend(nodes, cursor, moves))
  }
  const input = useMoveInput(
    node.fen,
    (move) => {
      insert([move])
      return true
    },
    { enabled: mode === 'Move' }
  )
  const drawing = shapes(node.comment)
  const previous = () => setCursor(node.parent ?? 0)
  const next = () => {
    const i = nodes.findIndex((n) => n.parent === cursor)
    if (i >= 0) setCursor(i)
  }
  useEffect(() => {
    function key(e) {
      if (
        training ||
        e.target.closest('input,select,textarea,button,[contenteditable=true]')
      )
        return
      if (e.key === 'ArrowLeft') {
        e.preventDefault()
        setCursor(node.parent ?? 0)
      }
      if (e.key === 'ArrowRight') {
        e.preventDefault()
        const i = nodes.findIndex((n) => n.parent === cursor)
        if (i >= 0) setCursor(i)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [cursor, node, nodes, setCursor, training])
  function mark(square) {
    if (mode === 'Arrow' && !origin) {
      setOrigin(square)
      return
    }
    const tag = mode === 'Arrow' ? 'cal' : 'csl',
      shape = color + (mode === 'Arrow' ? origin : '') + square
    setOrigin('')
    const rx = new RegExp('\\[%' + tag + ' ([^\\]]+)\\]', 'g')
    const items = [...node.comment.matchAll(rx)].flatMap((m) => m[1].split(','))
    const next = items.includes(shape)
      ? items.filter((s) => s !== shape)
      : [...items, shape]
    updateNode({
      comment: [
        node.comment.replace(rx, '').trim(),
        next.length ? '[%' + tag + ' ' + next.join(',') + ']' : '',
      ]
        .filter(Boolean)
        .join(' '),
    })
  }
  if (training)
    return (
      <BoardTraining
        {...{ request, nodes }}
        start={cursor}
        mode={training}
        close={() => setTraining('')}
      />
    )
  return (
    <section>
      <header className="wb-heading">
        <div>
          <small>ANALYSIS BOARD</small>
          <h1>
            {ch.headers.White && ch.headers.White !== '?'
              ? ch.headers.White + ' – ' + ch.headers.Black
              : doc.title}
          </h1>
        </div>
        <button className="primary" onClick={save}>
          Save to study
        </button>
      </header>
      <div className="wb-board-layout">
        <article className="wb-board-col">
          <div className="wb-live-board">
            <EvalBar
              score={analysis.score}
              orientation={flip ? 'black' : 'white'}
              source={analysis.engine}
              winner={analysis.over?.winner}
            />
            <div>
              <Board
                {...input}
                fen={node.fen}
                orientation={flip ? 'black' : 'white'}
                arrows={drawing.arrows}
                squareStyles={{ ...drawing.squares, ...input.squareStyles }}
                onSquareClick={mode === 'Move' ? input.onSquareClick : mark}
              />
            </div>
          </div>
          <div className="wb-live-score" role="status">
            <b>{analysis.engine}</b>{' '}
            {analysis.over?.kind ||
              analysis.error ||
              (analysis.score
                ? formatScore(analysis.score)
                : analysis.threat
                  ? 'Threat analysis'
                  : analysis.enabled
                    ? 'Evaluating…'
                    : 'Paused')}
            {analysis.result?.lines[0] && (
              <small>Depth {analysis.result.lines[0].depth}</small>
            )}
          </div>
          <footer>
            <button onClick={previous} disabled={!cursor}>
              ← Previous
            </button>
            <button
              onClick={next}
              disabled={!nodes.some((n) => n.parent === cursor)}
            >
              Next →
            </button>
            <button onClick={() => setFlip(!flip)}>Flip board</button>
          </footer>
          <div className="wb-filters">
            <select
              aria-label="Board tool"
              value={mode}
              onChange={(e) => {
                setOrigin('')
                setMode(e.target.value)
              }}
            >
              {['Move', 'Arrow', 'Square'].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            {mode !== 'Move' ? (
              <>
                <select
                  aria-label="Mark colour"
                  value={color}
                  onChange={(e) => setColor(e.target.value)}
                >
                  {Object.keys(colors).map((c, i) => (
                    <option value={c} key={c}>
                      {['Green', 'Red', 'Blue', 'Yellow'][i]}
                    </option>
                  ))}
                </select>
                <small>{origin ? 'Select destination' : 'Select square'}</small>
              </>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  act(() => {
                    const g = new Chess(node.fen)
                    const m = g.move(uci.trim())
                    insert([m.lan])
                    setUci('')
                  })
                }}
              >
                <input
                  aria-label="Enter move"
                  placeholder="Enter move"
                  value={uci}
                  onChange={(e) => setUci(e.target.value)}
                />
              </form>
            )}
          </div>
          <details>
            <summary>Train this position</summary>
            <button onClick={() => setTraining('Play')}>Play Stockfish</button>
            <button
              disabled={!nodes.some((n) => n.parent === cursor)}
              onClick={() => setTraining('Replay')}
            >
              Guess the move
            </button>
            <button
              disabled={
                node.fen.split(' ')[0].replace(/[^a-z]/gi, '').length > 7
              }
              onClick={() => setTraining('Tablebase')}
            >
              Tablebase drill
            </button>
          </details>
          <details>
            <summary>Study properties</summary>
            {['title', 'folder', 'tags'].map((k) => (
              <label key={k}>
                {k}
                <input
                  value={doc[k] || ''}
                  onChange={(e) => edit({ ...doc, [k]: e.target.value })}
                />
              </label>
            ))}
            <label>
              Type
              <select
                value={doc.kind}
                onChange={(e) => edit({ ...doc, kind: e.target.value })}
              >
                {['study', 'white', 'black', 'prep', 'model', 'notes'].map(
                  (s) => (
                    <option key={s} value={s}>
                      {['white', 'black'].includes(s) ? s + ' repertoire' : s}
                    </option>
                  )
                )}
              </select>
            </label>
            <button
              onClick={() =>
                act(async () =>
                  download(
                    (await request('export', { body: doc })).pgn,
                    doc.title
                  )
                )
              }
            >
              Export study PGN
            </button>
            <label>
              Start FEN
              <input value={start} onChange={(e) => setStart(e.target.value)} />
            </label>
            <button
              disabled={!start}
              onClick={() =>
                act(() => {
                  addChapter(blank(start))
                  setStart('')
                })
              }
            >
              Add position as chapter
            </button>
          </details>
        </article>
        <article className="wb-inspector">
          <div className="wb-filters">
            <select
              aria-label="Chapter"
              value={chapterIndex}
              onChange={(e) => {
                setChapter(+e.target.value)
                setCursor(0)
              }}
            >
              {doc.chapters.map((c, i) => (
                <option value={i} key={i}>
                  {i + 1}. {c.headers.Event || 'Chapter'}
                </option>
              ))}
            </select>
            <button onClick={() => addChapter(blank())}>Add chapter</button>
            <input
              aria-label="Chapter title"
              value={ch.headers.Event || ''}
              onChange={(e) =>
                patch({ headers: { ...ch.headers, Event: e.target.value } })
              }
            />
          </div>
          <Notation nodes={nodes} cursor={cursor} select={setCursor} />
          <div className="wb-filters">
            <button
              disabled={!cursor}
              onClick={() => apply(reorder(nodes, cursor, false))}
            >
              Promote line
            </button>
            <button
              disabled={!cursor}
              onClick={() => {
                if (window.confirm('Delete this move and its continuations?'))
                  apply(reorder(nodes, cursor, true))
              }}
            >
              Delete line
            </button>
            <select
              aria-label="Annotation symbol"
              value=""
              disabled={!cursor}
              onChange={(e) => {
                const n = +e.target.value
                updateNode({
                  nags: node.nags.includes(n)
                    ? node.nags.filter((x) => x !== n)
                    : [...node.nags, n],
                })
              }}
            >
              <option value="">Annotate</option>
              {Object.entries(symbols).map(([v, s]) => (
                <option key={v} value={v}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <textarea
            aria-label="Move comment"
            placeholder="Comment on this position"
            value={node.comment}
            onChange={(e) => updateNode({ comment: e.target.value })}
          />
          <div className="wb-tabs">
            {['Reference', 'Engine', 'Notes'].map((s) => (
              <button
                key={s}
                className={pane === s ? 'active' : ''}
                onClick={() => setPane(s)}
              >
                {s}
              </button>
            ))}
          </div>
          {pane === 'Reference' ? (
            <>
              <Reference
                {...{ request, filters, insert, findGames, source, setSource }}
                fen={node.fen}
              />
              <button
                disabled={
                  !cursor || !['Library', 'lichess', 'masters'].includes(source)
                }
                onClick={() =>
                  act(async () => {
                    const ids = []
                    let id = cursor
                    while (id) {
                      ids.unshift(id)
                      id = nodes[id].parent
                    }
                    const r = await request('novelty', {
                      body: {
                        fen: nodes[0].fen,
                        moves: ids.map((i) => nodes[i].uci),
                        filters,
                        source,
                      },
                    })
                    if (r.ply) setCursor(ids[r.ply - 1])
                    return r.ply
                      ? 'First move absent from ' + source + ': ' + r.move
                      : 'Entire line appears in ' + source
                  })
                }
              >
                Find first novelty
              </button>
            </>
          ) : pane === 'Engine' ? (
            <Engine {...{ analysis, insert, act }} />
          ) : (
            <Notes key={node.fen} fen={node.fen} {...{ request, act }} />
          )}
        </article>
      </div>
    </section>
  )
}
