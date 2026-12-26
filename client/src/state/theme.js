import { useSyncExternalStore } from 'react'
import { readStorage, writeStorage } from '../lib/storage.js'
import { DEFAULT_PALETTE, PALETTES } from './palettes.js'

// Two independent choices, both stored per browser and applied as attributes on
// <html> (index.html applies them before first paint to avoid a flash):
//   data-palette = one of PALETTES       (colour theme)
//   data-theme   = 'light' | 'dark'       (absent = follow the OS)
const MODE_KEY = 'cm.theme'
const PALETTE_KEY = 'cm.palette'

const listeners = new Set()
const emit = () => listeners.forEach((l) => l())

/** 'light' | 'dark' | null (follow the OS). */
export function getStoredTheme() {
  const t = readStorage(MODE_KEY, null)
  return t === 'light' || t === 'dark' ? t : null
}

export function getStoredPalette() {
  const p = readStorage(PALETTE_KEY, null)
  return PALETTES.some((x) => x.id === p) ? p : DEFAULT_PALETTE
}

export function applyTheme(theme) {
  const root = document.documentElement
  if (theme) root.setAttribute('data-theme', theme)
  else root.removeAttribute('data-theme')
  writeStorage(MODE_KEY, theme)
  emit()
}

export function applyPalette(id) {
  document.documentElement.setAttribute('data-palette', id)
  writeStorage(PALETTE_KEY, id)
  emit()
}

export function effectiveTheme(theme) {
  if (theme) return theme
  try {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

function subscribe(fn) {
  listeners.add(fn)
  let mq
  try {
    mq = window.matchMedia('(prefers-color-scheme: dark)')
    mq.addEventListener('change', fn)
  } catch { /* old browsers: OS changes apply on reload */ }
  return () => {
    listeners.delete(fn)
    mq?.removeEventListener('change', fn)
  }
}

let snap = null
function snapshot() {
  const mode = getStoredTheme()
  const palette = getStoredPalette()
  const effective = effectiveTheme(mode)
  if (!snap || snap.mode !== mode || snap.palette !== palette || snap.effective !== effective) {
    snap = { mode, palette, effective }
  }
  return snap
}

/** { mode, palette, effective } kept in sync across every picker on the page. */
export function useTheme() {
  return useSyncExternalStore(subscribe, snapshot, snapshot)
}
