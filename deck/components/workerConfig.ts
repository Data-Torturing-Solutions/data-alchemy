// One place for the audience worker's base URL and room code.
// Build/dev time:  VITE_WORKER_URL=https://data-alchemy-audience.<you>.workers.dev npm run dev
// Run time (no rebuild): append ?worker=https://...&room=CODE to the deck URL once; it is remembered
// in localStorage for this browser.
const KEY = 'data-alchemy-worker'

function fromQuery(name: string): string | null {
  if (typeof window === 'undefined') return null
  return new URLSearchParams(window.location.search).get(name)
}

export function workerBase(): string {
  const q = fromQuery('worker')
  if (q && typeof window !== 'undefined') window.localStorage.setItem(KEY, q)
  const stored = typeof window !== 'undefined' ? window.localStorage.getItem(KEY) : null
  const env = (import.meta.env.VITE_WORKER_URL as string | undefined) || ''
  return (q || stored || env || 'http://localhost:8787').replace(/\/$/, '')
}

/** True when the worker base is this machine: fine for rehearsal, useless on a printed QR code. */
export function isLocalWorker(base = workerBase()): boolean {
  try {
    const h = new URL(base).hostname
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || h === '::1' || h.endsWith('.localhost')
  }
  catch {
    return true
  }
}

export function roomCode(): string {
  const q = fromQuery('room')
  const env = (import.meta.env.VITE_WORKER_ROOM as string | undefined) || ''
  return (q || env || 'GOLD').toUpperCase()
}

export function joinUrl(): string {
  return `${workerBase()}/?room=${encodeURIComponent(roomCode())}`
}

/** Resolves true if the worker answers /api/health within `ms`. Uses no-cors (the worker sends no
 *  CORS headers): an opaque response still proves the host is reachable; a network error does not. */
export async function workerReachable(ms = 2500): Promise<boolean> {
  const ctl = new AbortController()
  const t = setTimeout(() => ctl.abort(), ms)
  try {
    await fetch(`${workerBase()}/api/health?ts=${Date.now()}`, { mode: 'no-cors', cache: 'no-store', signal: ctl.signal })
    return true
  }
  catch {
    return false
  }
  finally {
    clearTimeout(t)
  }
}
