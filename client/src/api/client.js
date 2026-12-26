// Thin fetch wrapper for the ChessMetrics Flask API (see backend/CONTRACTS.md).
//
// - Base URL comes from VITE_API_URL. Empty (the default) means same origin,
//   which is what the Vite dev proxy (/api -> Flask) expects.
// - Session auth is a cookie, so every request uses credentials: "include".
// - Non-2xx responses throw an ApiError carrying `status` and the `{error}` text.
// - A 401 outside /api/auth/* calls the registered unauthorized handler
//   (the app routes to /connect).

const RAW_BASE = import.meta.env.VITE_API_URL ?? ''
export const API_BASE = String(RAW_BASE).trim().replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(message, status, body) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

let unauthorizedHandler = () => {
  if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/connect')) {
    window.location.assign('/connect')
  }
}

/** Register what happens on a 401 (the router installs a navigate() call). */
export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn
}

// Dev-only mock transport, installed by src/api/mock when VITE_MOCK=1.
let mockHandler = null
export function setMockHandler(fn) {
  mockHandler = fn
}

export function apiUrl(path, params) {
  const p = path.startsWith('/') ? path : `/${path}`
  const qs = buildQuery(params)
  return `${API_BASE}${p}${qs ? `?${qs}` : ''}`
}

function buildQuery(params) {
  if (!params) return ''
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    sp.set(k, String(v))
  }
  return sp.toString()
}

export async function request(path, { method = 'GET', params, body, signal } = {}) {
  const isAuthCall = path.startsWith('/api/auth/')

  if (mockHandler) {
    try {
      return await mockHandler({ method, path, params: params || {}, body })
    } catch (err) {
      if (err?.status === 401 && !isAuthCall) unauthorizedHandler()
      throw err
    }
  }

  let res
  try {
    res = await fetch(apiUrl(path, params), {
      method,
      credentials: 'include',
      signal,
      headers: {
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...(import.meta.env.VITE_DESKTOP === '1' && { 'X-Workbench': sessionStorage.getItem('workbench-session') || '' }),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new ApiError('Could not reach the ChessMetrics server.', 0)
  }

  const text = await res.text()
  let data = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = { error: text.slice(0, 200) }
    }
  }

  if (!res.ok) {
    if (res.status === 401 && !isAuthCall) unauthorizedHandler()
    const message = data?.error || `Request failed (${res.status})`
    throw new ApiError(message, res.status, data)
  }
  return data
}

export const api = {
  get: (path, params, opts) => request(path, { ...opts, params }),
  post: (path, body, opts) => request(path, { ...opts, method: 'POST', body: body ?? {} }),
}
