// Render each terminal recording in public/demos/*.cast to an MP4 (1280x720) with asciinema-player in
// headless Chromium, so a demo can be played from a USB stick or the PPTX if the laptop or the pipeline
// misbehaves on stage. Recordings come from scripts/record_demos.py.
// Usage: node scripts/render_demos.mjs [name ...]   -> dist/demos/<name>.mp4 (needs ffmpeg on PATH)
import { createServer } from 'node:http'
import { createReadStream, existsSync, mkdirSync, readdirSync, rmSync, statSync } from 'node:fs'
import { extname, join, resolve } from 'node:path'
import { execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright-chromium')

const deck = resolve('.')
const casts = join(deck, 'public/demos')
const out = join(deck, 'dist/demos')
mkdirSync(out, { recursive: true })
const names = process.argv.slice(2).length ? process.argv.slice(2)
  : readdirSync(casts).filter(f => f.endsWith('.cast')).map(f => f.slice(0, -5))

const page = (name) => `<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="/node_modules/asciinema-player/dist/bundle/asciinema-player.css">
<style>html,body{margin:0;background:#0f1a2e;height:100%;font-family:Jost,system-ui,sans-serif}
#bar{height:44px;display:flex;align-items:center;gap:12px;padding:0 24px;color:#cbd5e1;font-size:18px}
#bar b{color:#e8b54a;font-family:ui-monospace,Consolas,monospace;font-weight:600}
#bar span{margin-left:auto;font-size:14px;color:#8a97ab}
#p{position:absolute;top:44px;left:16px;right:16px;bottom:16px}
.ap-player{border-radius:6px}</style></head><body>
<div id="bar">recorded run: <b>make ${name}</b><span>Data Alchemy · replay from the committed snapshot</span></div>
<div id="p"></div>
<script src="/node_modules/asciinema-player/dist/bundle/asciinema-player.min.js"></script>
<script>
const p = AsciinemaPlayer.create('/public/demos/${name}.cast', document.getElementById('p'),
  { autoPlay: false, fit: 'both', controls: false, theme: 'monokai', terminalFontSize: '15px' });
window.__ended = false;
p.addEventListener('ended', () => { window.__ended = true });
window.__player = p;
</script></body></html>`

const types = { '.js': 'text/javascript', '.css': 'text/css', '.cast': 'text/plain; charset=utf-8',
  '.wasm': 'application/wasm', '.html': 'text/html' }
const server = createServer((req, res) => {
  const u = new URL(req.url, 'http://x')
  if (u.pathname === '/play') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); return res.end(page(u.searchParams.get('n')))
  }
  const f = join(deck, decodeURIComponent(u.pathname))
  if (!f.startsWith(deck) || !existsSync(f) || statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'content-type': types[extname(f)] || 'application/octet-stream' })
  createReadStream(f).pipe(res)
})
await new Promise(r => server.listen(0, '127.0.0.1', r))
const base = `http://127.0.0.1:${server.address().port}`

const browser = await chromium.launch()
for (const name of names) {
  const tmp = join(out, `.rec-${name}`)
  rmSync(tmp, { recursive: true, force: true })
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 },
    recordVideo: { dir: tmp, size: { width: 1280, height: 720 } } })
  const pg = await ctx.newPage()
  await pg.goto(`${base}/play?n=${encodeURIComponent(name)}`)
  await pg.waitForFunction(() => window.__player)
  await pg.waitForTimeout(800)
  const t0 = Date.now()
  await pg.evaluate(() => window.__player.play())
  await pg.waitForFunction(() => window.__ended, null, { timeout: 180000, polling: 200 })
  await pg.waitForTimeout(2500) // hold the last frame
  await ctx.close()
  const webm = readdirSync(tmp).find(f => f.endsWith('.webm'))
  const mp4 = join(out, `${name}.mp4`)
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-ss', '0.6', '-i', join(tmp, webm),
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-preset', 'medium', '-movflags', '+faststart', mp4])
  rmSync(tmp, { recursive: true, force: true })
  // poster for the PPTX video slide: the finished run (last frame)
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-sseof', '-0.5', '-i', mp4, '-frames:v', '1', '-update', '1',
    join(out, `${name}.png`)])
  console.log(`render_demos: wrote dist/demos/${name}.mp4 (${(statSync(mp4).size / 1e6).toFixed(1)} MB, ${((Date.now() - t0) / 1000).toFixed(1)} s)`)
}
await browser.close()
server.close()
