// localStorage helpers that never throw (private mode, disabled storage, quota).
export function readStorage(key, fallback = null) {
  try {
    const raw = window.localStorage.getItem(key)
    return raw === null ? fallback : JSON.parse(raw)
  } catch {
    return fallback
  }
}

export function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
    if (import.meta.env.VITE_DESKTOP === '1') {
      window.dispatchEvent(new CustomEvent('career-preference', { detail: {key,value} }))
    }
  } catch {
    /* storage unavailable: ignore */
  }
}
