// Parse slides.md with Slidev's own parser and substitute %{figures}, exactly as the Slidev
// preparser does, then print JSON [{no, frontmatter, content, note}] for the PPTX builder.
import { readFileSync } from 'node:fs'
import { parse } from '@slidev/parser'
import { workerValues } from './worker_values.mjs'

const values = JSON.parse(readFileSync('figures.json', 'utf8')).values
Object.assign(values, workerValues())
const sub = (s, where) => (s || '').replace(/%\{([a-z0-9_]+)\}/g, (_m, k) => {
  if (!(k in values)) throw new Error(`${where}: unknown figure %{${k}}`)
  return values[k]
})
const md = await parse(readFileSync('slides.md', 'utf8'), 'slides.md')
const out = md.slides.map((s, i) => ({
  no: i + 1,
  frontmatter: s.frontmatter,
  content: sub(s.content, `slide ${i + 1}`),
  note: sub(s.note, `slide ${i + 1} notes`),
}))
process.stdout.write(JSON.stringify(out))
