import { createElement, useCallback, useEffect, useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, BookOpen, Crosshair, Layers3, ChartNoAxesCombined } from 'lucide-react'
import DatabaseView from './Database.jsx'
import Editor from './Editor.jsx'
import { LichessStudy, ReferenceUpdates } from './Exchanges.jsx'
import Preparation from './Preparation.jsx'
import { api, blank, extend, mainPly } from './data.js'
import './workbench.css'

const fresh = (chapters = [blank()], kind = 'study') => ({
  title: chapters[0].headers.Event || 'New study',
  kind,
  chapters,
})
export default function Workbench() {
  const cache = useQueryClient()
  const libraries = useQuery({
    queryKey: ['libraries'],
    queryFn: () => api('libraries'),
  })
  const [library, setLibrary] = useState('My games'),
    [libraryName, setLibraryName] = useState('')
  const [page, setPage] = useState('Database'),
    [doc, setDoc] = useState(() => fresh()),
    [dirty, setDirty] = useState(false)
  const [filters, setFilters] = useState({}),
    [chapterIndex, setChapter] = useState(0),
    [cursor, setCursor] = useState(0)
  const [message, setMessage] = useState(''),
    [busy, setBusy] = useState(false),
    [revision, setRevision] = useState(0)
  const [saving, setSaving] = useState(false),
    [dest, setDest] = useState(''),
    [title, setTitle] = useState(''),
    [kind, setKind] = useState('study')
  const request = useMemo(() => {
    const base = encodeURIComponent(library) + '/'
    const call = (path, options) => api(base + path, options)
    call.base = base
    return call
  }, [library])
  const refresh = useCallback(() => {
    setRevision((v) => v + 1)
    cache.invalidateQueries()
  }, [cache])
  const act = useCallback(async (fn, success = '') => {
    setBusy(true)
    setMessage('')
    try {
      const result = await fn()
      setMessage(success || (typeof result === 'string' ? result : ''))
    } catch (e) {
      setMessage(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }, [])
  const edit = (d) => {
    setDoc(d)
    setDirty(true)
  }
  const discard = () => !dirty || window.confirm('Discard unsaved study edits?')
  const load = (document, ply = 0) => {
    setDoc(document)
    setChapter(0)
    setCursor(mainPly(document.chapters[0].nodes, ply))
    setDirty(false)
    setPage('Board')
    setSaving(false)
  }
  const addChapter = (ch) => {
    edit({ ...doc, chapters: [...doc.chapters, ch] })
    setChapter(doc.chapters.length)
    setCursor(0)
  }
  const openChapter = (ch, type = 'study') => {
    if (discard()) {
      load(fresh([ch], type))
      setDirty(true)
    }
  }
  const openReport = (id, row) => {
    if (discard())
      act(async () => {
        const saved = await request('studies/' + id)
        const key = (fen) => fen.split(' ').slice(0, 4).join(' ')
        for (const [index, ch] of saved.chapters.entries()) {
          const start = ch.nodes.findIndex(
            (n) => key(n.fen) === key(row.root || row.fen)
          )
          if (start < 0) continue
          const result = extend(
            ch.nodes,
            start,
            row.moves || (row.move ? [row.move] : [])
          )
          const changed = result.nodes.length !== ch.nodes.length
          saved.chapters[index] = { ...ch, nodes: result.nodes }
          load(saved)
          setChapter(index)
          setCursor(result.cursor)
          setDirty(changed)
          return
        }
        throw Error('The repertoire changed. Refresh the report.')
      })
  }
  const switchLibrary = (name) => {
    if (discard()) {
      setLibrary(name)
      setDoc(fresh())
      setDirty(false)
      setFilters({})
      setChapter(0)
      setCursor(0)
      setPage('Database')
      setSaving(false)
    }
  }
  const importFile = (file, study) => {
    if (study && !discard()) return
    act(async () => {
      const body = new FormData()
      body.set('file', file)
      body.set('mode', study ? 'study' : 'games')
      const r = await request('import', { body })
      if (study) {
        load({ ...fresh(r), title: file.name.replace(/\.pgn$/i, '') })
        setDirty(true)
        return 'Study imported. Save to keep the chapters.'
      }
      refresh()
      return (
        r.imported +
        ' imported · ' +
        r.duplicates +
        ' duplicates · ' +
        r.skipped +
        ' skipped. ' +
        r.errors.join(' ')
      )
    })
  }
  const studies = useQuery({
    queryKey: [library, 'save-targets', revision],
    queryFn: () => request('studies'),
    enabled: saving,
  })
  const save = () => {
    setTitle(doc.title)
    setKind(doc.kind)
    setDest(doc.id ? 'current' : 'new')
    setSaving(true)
  }
  const saveNow = () =>
    act(async () => {
      let data = { ...doc, title, kind }
      if (dest === 'new') {
        delete data.id
        delete data.revision
      } else if (dest !== 'current') {
        const existing = await request('studies/' + dest)
        data = {
          ...existing,
          chapters: [...existing.chapters, doc.chapters[chapterIndex]],
        }
      }
      const saved = await request('studies', { body: data })
      load(saved)
      setChapter(
        dest === 'current' || dest === 'new'
          ? chapterIndex
          : saved.chapters.length - 1
      )
      refresh()
      return 'Study saved'
    })
  useEffect(() => {
    if (!dirty) return
    const warn = (e) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  return (
    <main className="wb">
      <aside>
        <div className="wb-brand">
          <Layers3 />
          <b>ChessMetrics</b>
        </div>
        <nav>
          {[
            [Database, 'Database'],
            [BookOpen, 'Board'],
            [Crosshair, 'Preparation'],
            [ChartNoAxesCombined, 'Player career'],
          ].map(([Icon, label]) => (
            <button
              key={label}
              className={page === label ? 'active' : ''}
              disabled={busy}
              onClick={() => setPage(label)}
            >
              {createElement(Icon, { size: 17 })}
              {label}
              {label === 'Board' && dirty ? ' •' : ''}
            </button>
          ))}
        </nav>
        <div className="wb-libraries">
          <small>LIBRARIES</small>
          {libraries.data?.map((name) => (
            <button
              key={name}
              disabled={busy}
              className={name === library ? 'chosen' : ''}
              onClick={() => {
                if (name !== library) switchLibrary(name)
                else setPage('Database')
              }}
            >
              <Database size={14} />
              {name}
            </button>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const name = libraryName.trim()
              if (!name || !discard()) return
              act(async () => {
                await api('libraries', { body: { name } })
                await libraries.refetch()
                setLibraryName('')
                setLibrary(name)
                setDirty(false)
                setDoc(fresh())
                setCursor(0)
                setChapter(0)
                setFilters({})
                setPage('Database')
              })
            }}
          >
            <input
              aria-label="New database name"
              placeholder="New database"
              value={libraryName}
              onChange={(e) => setLibraryName(e.target.value)}
            />
            <button disabled={!libraryName.trim() || busy}>Create</button>
          </form>
        </div>
      </aside>
      <div className="wb-main">
        <div className="wb-status" role="status">
          {busy
            ? 'Working…'
            : message || libraries.error?.message || 'Local workspace'}
          {dirty && <span>Unsaved study</span>}
        </div>
        <div inert={busy || saving ? true : undefined}>
          <div hidden={page !== 'Database'}>
            <DatabaseView
              key={library}
              {...{
                library,
                request,
                filters,
                setFilters,
                importFile,
                busy,
                revision,
              }}
              openGame={(r) => {
                if (discard())
                  act(async () =>
                    load(fresh([await request('games/' + r.id)]), r.ply)
                  )
              }}
              openStudy={(id) => {
                if (discard())
                  act(async () => load(await request('studies/' + id)))
              }}
            />
            <ReferenceUpdates key={library} {...{ request, act, refresh }} />
          </div>
          {page === 'Board' && (
            <Editor
              {...{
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
                addChapter,
              }}
              findGames={(fen, move) => {
                setFilters({ ...filters, fen, move, match: 'position' })
                setPage('Database')
              }}
            />
          )}
          {page === 'Board' && (
            <LichessStudy
              {...{ request, act, doc }}
              load={(chapters) => {
                if (discard()) {
                  load(fresh(chapters))
                  setDirty(true)
                }
              }}
            />
          )}
          {page === 'Preparation' && (
            <Preparation
              {...{ request, revision, refresh, act, openChapter, openReport }}
              openPosition={(fen) => openChapter(blank(fen))}
              findGames={(f) => {
                setFilters(f)
                setPage('Database')
              }}
            />
          )}
          {page === 'Player career' && <iframe className="wb-career" title="Career dashboard and training" src={'/career.html?library='+encodeURIComponent(library)}/>}
        </div>
      </div>
      {saving && (
        <div className="wb-overlay">
          <form
            role="dialog"
            aria-label="Save to study"
            onSubmit={(e) => {
              e.preventDefault()
              saveNow()
            }}
          >
            <h2>Save to study</h2>
            <label>
              Destination
              <select value={dest} onChange={(e) => setDest(e.target.value)}>
                {doc.id && <option value="current">Update this study</option>}
                <option value="new">Create new study</option>
                {studies.data
                  ?.filter((s) => s.id !== doc.id)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      Add chapter to {s.title}
                    </option>
                  ))}
              </select>
            </label>
            {['new', 'current'].includes(dest) && (
              <>
                <label>
                  Title
                  <input
                    required
                    autoFocus
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </label>
                <label>
                  Type
                  <select
                    value={kind}
                    onChange={(e) => setKind(e.target.value)}
                  >
                    {['study', 'white', 'black', 'prep', 'model', 'notes'].map(
                      (k) => (
                        <option key={k} value={k}>
                          {k === 'white' || k === 'black'
                            ? k + ' repertoire'
                            : k}
                        </option>
                      )
                    )}
                  </select>
                </label>
              </>
            )}
            <footer>
              <button
                type="button"
                disabled={busy}
                onClick={() => setSaving(false)}
              >
                Cancel
              </button>
              <button className="primary" disabled={busy}>
                Save
              </button>
            </footer>
            <p>{message}</p>
          </form>
        </div>
      )}
    </main>
  )
}
