// Serve the built deck (dist/site) and screenshot every slide at 1x (1280x720), plus each
// mermaid diagram at 2x for the PPTX builder. Usage: node scripts/screenshots.mjs [--slides 1,5,9]
// Env: WORKER_URL to point the embeds at another worker (default: worker.config.json, devdottalk.assizedata.co.uk).
import { createServer } from 'node:http'
import { createReadStream, existsSync, mkdirSync, statSync } from 'node:fs'
import { extname, join, resolve } from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
let chromium
try { ({ chromium } = require('playwright-chromium')) }
catch { ({ chromium } = require('playwright')) }

const root = resolve('dist/site')
if (!existsSync(join(root, 'index.html'))) { console.error('run `npm run build` first'); process.exit(1) }
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.json': 'application/json', '.woff2': 'font/woff2', '.ico': 'image/x-icon' }
const server = createServer((req, res) => {
  const p = decodeURIComponent(new URL(req.url, 'http://x').pathname)
  let f = join(root, p)
  if (!f.startsWith(root) || !existsSync(f) || statSync(f).isDirectory()) f = join(root, 'index.html')
  res.writeHead(200, { 'content-type': types[extname(f)] || 'application/octet-stream' })
  createReadStream(f).pipe(res)
})
await new Promise(r => server.listen(0, '127.0.0.1', r))
const base = `http://127.0.0.1:${server.address().port}`
const arg = process.argv.indexOf('--slides')
const only = arg > 0 ? process.argv[arg + 1].split(',').map(Number) : null

const launch = {}
if (process.env.CHROMIUM_PATH) launch.executablePath = process.env.CHROMIUM_PATH
const browser = await chromium.launch(launch)
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 })
const q = process.env.WORKER_URL ? `?worker=${encodeURIComponent(process.env.WORKER_URL)}` : ''
await page.goto(`${base}/1${q}`, { waitUntil: 'networkidle' })
const { parse } = await import('@slidev/parser')
const { readFileSync } = await import('node:fs')
const total = (await parse(readFileSync('slides.md', 'utf8'), 'slides.md')).slides.length
mkdirSync('dist/screens', { recursive: true })
mkdirSync('dist/diagrams', { recursive: true })
const report = []
for (let i = 1; i <= total; i++) {
  if (only && !only.includes(i)) continue
  await page.goto(`${base}/${i}`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(process.env.WORKER_URL ? 3500 : 1200)
  const name = String(i).padStart(2, '0')
  await page.screenshot({ path: `dist/screens/${name}.png` })
  // overflow check: any element inside the slide that sticks out of the slide canvas
  const overflow = await page.evaluate(() => {
    const layout = [...document.querySelectorAll('#slide-content .slidev-layout')]
      .find(el => el.getBoundingClientRect().width > 0 && getComputedStyle(el).visibility !== 'hidden' && el.offsetParent !== null)
    if (!layout) return ['no layout']
    const box = layout.getBoundingClientRect()
    const bad = []
    for (const el of layout.querySelectorAll('*')) {
      const r = el.getBoundingClientRect()
      if (r.width === 0 || r.height === 0) continue
      if (el.closest('.stage-strip')) continue
      if (r.bottom > box.bottom + 2 || r.right > box.right + 2)
        bad.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')} bottom+${Math.round(r.bottom - box.bottom)} right+${Math.round(r.right - box.right)}`)
    }
    // content clipped *inside* a box (a long code line in a <pre>, a table in an overflow container)
    for (const el of layout.querySelectorAll('pre, .slidev-code, .slidev-code-wrapper, table')) {
      if (el.getBoundingClientRect().width === 0) continue
      if (el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 2)
        bad.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')} clipped inside: content ${el.scrollWidth}x${el.scrollHeight} > box ${el.clientWidth}x${el.clientHeight}`)
    }
    return bad.slice(0, 5)
  })
  const diagrams = page.locator('#slide-content .mermaid:visible')
  for (let k = 0; k < await diagrams.count(); k++) {
    // 2x for a crisp picture in the PPTX
    const hi = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 2 })
    await hi.goto(`${base}/${i}`, { waitUntil: 'networkidle' })
    await hi.waitForTimeout(1200)
    await hi.locator('#slide-content .mermaid:visible').nth(k).screenshot({ path: `dist/diagrams/slide-${name}-${k}.png`, omitBackground: true })
    await hi.close()
  }
  report.push({ slide: i, overflow })
  console.log(`slide ${name}${overflow.length ? '  OVERFLOW: ' + overflow.join('; ') : ''}`)
}
await browser.close()
server.close()
const bad = report.filter(r => r.overflow.length)
console.log(`${report.length} slides captured to dist/screens; ${bad.length} with overflow`)
