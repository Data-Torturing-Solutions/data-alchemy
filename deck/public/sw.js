// Service worker for the deck: precaches the whole built site so the deck runs with no network
// (bad venue wifi). The live audience screens are cross-origin iframes from the Worker and are never cached:
// offline, WorkerScreen shows its built-in fallback instead.
// precache-manifest.json is written after `slidev build` by scripts/pwa_precache.mjs; its version changes whenever
// any file changes, which installs a new cache and drops the old one.
// The browser only installs a new service worker when this file's bytes change, so the build stamps the same
// version here as well: every deploy that changes the deck changes sw.js and reaches installed copies.
const BUILD = '__PRECACHE_VERSION__'
const PREFIX = 'data-alchemy-deck-'

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const res = await fetch('/precache-manifest.json', { cache: 'no-store' })
    const { version, files } = await res.json()
    const cache = await caches.open(PREFIX + version)
    // cache: 'reload' skips the HTTP cache so a new version never stores stale copies
    await cache.addAll(files.map((f) => new Request(f, { cache: 'reload' })))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const res = await fetch('/precache-manifest.json', { cache: 'no-store' }).catch(() => null)
    const current = res && res.ok ? PREFIX + (await res.json()).version : null
    if (current) {
      for (const key of await caches.keys()) if (key.startsWith(PREFIX) && key !== current) await caches.delete(key)
    }
    await self.clients.claim()
  })())
})

async function fromCache(request) {
  for (const key of (await caches.keys()).filter((k) => k.startsWith(PREFIX)).reverse()) {
    // ignoreVary: module scripts and stylesheets are requested with an Origin header, and a server that answers
    // with `Vary: Origin` would otherwise make every precached copy miss
    const hit = await (await caches.open(key)).match(request, { ignoreSearch: true, ignoreVary: true })
    if (hit) return hit
  }
  return undefined
}

self.addEventListener('fetch', (event) => {
  const req = event.request
  const url = new URL(req.url)
  if (req.method !== 'GET' || url.origin !== self.location.origin) return // live worker screens: straight to network
  if (url.pathname === '/precache-manifest.json' || url.pathname === '/sw.js') return

  if (req.mode === 'navigate') {
    // network first (fresh deck when online), then the cached app shell: every slide route is /index.html
    event.respondWith((async () => {
      try {
        const res = await fetch(req)
        if (res.ok) return res
        throw new Error(String(res.status))
      } catch {
        return (await fromCache('/index.html')) || (await fromCache('/')) || Response.error()
      }
    })())
    return
  }
  // hashed assets, fonts and images: cache first
  event.respondWith((async () => (await fromCache(req)) || fetch(req))())
})
