import { defineAppSetup } from '@slidev/types'

// PWA: register the service worker (public/sw.js) in the built deck only. `slidev` dev and exports don't need it,
// and a worker left over from a dev session would serve stale files.
// When a new deploy's service worker takes over a page that an older one was serving, reload once so the page and
// its lazily loaded slide chunks come from the same build (otherwise the switch can leave a blank page).
export default defineAppSetup(() => {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator) || location.protocol === 'file:')
    return
  const hadController = !!navigator.serviceWorker.controller
  let reloaded = false
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (!hadController || reloaded)
      return
    reloaded = true
    location.reload()
  })
  window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => {}) })
})
