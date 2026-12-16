import { defineAppSetup } from '@slidev/types'

// PWA: register the service worker (public/sw.js) in the built deck only. `slidev` dev and exports don't need it,
// and a worker left over from a dev session would serve stale files.
export default defineAppSetup(() => {
  if (import.meta.env.PROD && 'serviceWorker' in navigator && location.protocol !== 'file:')
    window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => {}) })
})
