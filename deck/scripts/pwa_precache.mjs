// Runs after `slidev build`: lists every file in dist/site for the service worker (public/sw.js) to precache,
// with a version hash of their contents, so the installed deck works offline and updates when anything changes.
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const site = fileURLToPath(new URL('../dist/site/', import.meta.url))
const skip = new Set(['sw.js', 'precache-manifest.json', '_redirects', '_headers', '404.html'])

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name)
    return statSync(p).isDirectory() ? walk(p) : [p]
  })
}

const hash = createHash('sha256')
const files = []
let bytes = 0
for (const p of walk(site).sort()) {
  const rel = relative(site, p).split(sep).join('/')
  const buf = readFileSync(p)
  if (rel === 'sw.js') hash.update(rel).update(buf) // a new service worker also gets a fresh cache
  if (skip.has(rel)) continue
  hash.update(rel).update(buf)
  bytes += buf.length
  files.push('/' + rel.split('/').map(encodeURIComponent).join('/'))
}
files.unshift('/')
const version = hash.digest('hex').slice(0, 12)
writeFileSync(join(site, 'precache-manifest.json'), JSON.stringify({ version, files }, null, 0) + '\n')
console.log(`pwa_precache: ${files.length} files, ${(bytes / 1048576).toFixed(1)} MB, version ${version}`)
