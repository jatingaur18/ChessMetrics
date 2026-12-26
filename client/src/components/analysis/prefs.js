import { useState } from 'react'
import { writeStorage } from '../../lib/storage.js'

/** useState persisted to localStorage (per-viewer convenience; falls back silently). */
export function useStoredState(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(key)
      return raw === null ? initial : JSON.parse(raw)
    } catch {
      return initial
    }
  })
  const set = (v) => {
    setValue(v)
    writeStorage(key, v)
  }
  return [value, set]
}

/** Engine on/off and line count, shared by the game viewer and the analysis board. */
export function useEnginePrefs() {
  const [enabled, setEnabled] = useStoredState('cm.engine.on', true)
  const [multipv, setMultipv] = useStoredState('cm.engine.lines', 3)
  return { enabled, setEnabled, multipv, setMultipv }
}
