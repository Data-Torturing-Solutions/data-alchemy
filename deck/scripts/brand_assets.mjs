// Render the deck's SVG brand assets to PNG with Playwright Chromium (no cairo needed):
//   public/img/opus.png            (1800x400, from public/img/opus.svg; committed, used by the slides)
//   dist/brand/assize-logo-dark.png  (navy piece drawn light, for dark backgrounds; used by the PPTX)
//   dist/brand/assize-logo-light.png (navy piece as-is, for light backgrounds)
// Jost is loaded from public/fonts so text in the SVGs renders in the brand font.
// Usage (from deck/): node scripts/brand_assets.mjs
import { mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
let chromium
try { ({ chromium } = require('playwright-chromium')) }
catch { ({ chromium } = require('playwright')) }

const fontFace = ['Regular:400', 'Medium:500', 'SemiBold:600', 'Bold:700'].map((x) => {
  const [name, w] = x.split(':')
  return `@font-face{font-family:Jost;font-weight:${w};src:url(${pathToFileURL(resolve(`public/fonts/Jost-${name}.ttf`))})}`
}).join('')

const jobs = [
  { svg: 'public/img/opus.svg', out: 'public/img/opus.png', w: 1800, h: 400 },
  { svg: 'public/assize-logo-dark.svg', out: 'dist/brand/assize-logo-dark.png', w: 512, h: 512 },
  { svg: 'public/assize-logo-light.svg', out: 'dist/brand/assize-logo-light.png', w: 512, h: 512 },
]
mkdirSync('dist/brand', { recursive: true })
const launch = process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}
const browser = await chromium.launch(launch)
for (const j of jobs) {
  const page = await browser.newPage({ viewport: { width: j.w, height: j.h }, deviceScaleFactor: 1 })
  const svg = readFileSync(j.svg, 'utf8').replace('<svg ', `<svg width="${j.w}" height="${j.h}" `)
  await page.setContent(`<!doctype html><html><head><style>${fontFace}html,body{margin:0;background:transparent}svg{display:block}</style></head><body>${svg}</body></html>`)
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(200)
  await page.locator('svg').first().screenshot({ path: j.out, omitBackground: true })
  await page.close()
  console.log(`brand_assets: ${j.out}`)
}
await browser.close()
