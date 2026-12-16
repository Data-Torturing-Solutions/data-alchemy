// Worker URL values for %{...} tokens in slides.md, shared by setup/preparser.ts (Slidev) and
// scripts/slides_json.mjs (PPTX). Default from worker.config.json; VITE_WORKER_URL / WORKER_URL and
// VITE_WORKER_ROOM override it (e.g. VITE_WORKER_URL=http://localhost:8787 for `wrangler dev`).
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))

export function workerValues(env = process.env) {
  const cfg = JSON.parse(readFileSync(join(here, '..', 'worker.config.json'), 'utf8'))
  const url = (env.VITE_WORKER_URL || env.WORKER_URL || cfg.url).replace(/\/$/, '')
  const room = (env.VITE_WORKER_ROOM || cfg.room).toUpperCase()
  const joinUrl = `${url}/?room=${encodeURIComponent(room)}`
  return { worker_url: url, worker_room: room, worker_join: joinUrl, worker_join_display: joinUrl.replace(/^https?:\/\//, '') }
}

/** True for a worker on this machine: no phone in the audience can open it. */
export function isLocalUrl(url) {
  try {
    const h = new URL(url).hostname
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || h === '::1' || h.endsWith('.localhost')
  }
  catch {
    return true
  }
}
