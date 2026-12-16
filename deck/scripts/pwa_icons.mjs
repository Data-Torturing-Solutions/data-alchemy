// Renders the PWA icons (public/icons/*.png) from the Assize tangram logo on the deck's navy.
// Run after changing the logo: `npm run pwa:icons`. The PNGs are committed, so a normal build does not need this.
import { mkdirSync, readFileSync } from 'node:fs'
import { chromium } from 'playwright-chromium'

const svg = readFileSync(new URL('../public/assize-logo-dark.svg', import.meta.url), 'utf8')
const out = new URL('../public/icons/', import.meta.url)
mkdirSync(out, { recursive: true })

// pad = share of the icon left around the logo. Maskable icons keep the logo inside the 80% safe zone.
const icons = [
  { name: 'icon-192.png', size: 192, pad: 0.12 },
  { name: 'icon-512.png', size: 512, pad: 0.12 },
  { name: 'icon-maskable-512.png', size: 512, pad: 0.22 },
  { name: 'apple-touch-icon.png', size: 180, pad: 0.14 },
]

const launch = {}
if (process.env.CHROMIUM_PATH) launch.executablePath = process.env.CHROMIUM_PATH
const browser = await chromium.launch(launch)
const page = await browser.newPage()
for (const { name, size, pad } of icons) {
  const inner = Math.round(size * (1 - 2 * pad))
  await page.setViewportSize({ width: size, height: size })
  await page.setContent(`<html><body style="margin:0;width:${size}px;height:${size}px;background:#12203c;
    display:flex;align-items:center;justify-content:center">
    <div style="width:${inner}px;height:${inner}px">${svg.replace('<svg ', '<svg width="100%" height="100%" ')}</div></body></html>`)
  await page.screenshot({ path: new URL(name, out).pathname.replace(/^\/([A-Za-z]:)/, '$1'), omitBackground: false })
  console.log(`icons/${name}`)
}
await browser.close()
