// Substitutes %{key} in slides.md (slide bodies AND speaker notes) with the formatted value
// from figures.json, which deck/scripts/figures.py builds from pipeline output.
// The PPTX builder (scripts/build_pptx.py) applies the same substitution, so slides.md stays the
// single source of truth for text and figures.json for numbers. An unknown key fails the build.
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { definePreparserSetup } from '@slidev/types'
import { workerValues } from '../scripts/worker_values.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const TOKEN = /%\{([a-z0-9_]+)\}/g

export default definePreparserSetup(() => {
  const figures = JSON.parse(readFileSync(join(here, '..', 'figures.json'), 'utf8'))
  const values: Record<string, string> = figures.values
  // worker_url, worker_room, worker_join, worker_join_display: default https://devdottalk.assizedata.co.uk
  // (worker.config.json), overridable at build time with VITE_WORKER_URL=... npx slidev build
  Object.assign(values, workerValues())
  return [
    {
      name: 'figures',
      transformRawLines(lines: string[]) {
        for (let i = 0; i < lines.length; i++) {
          lines[i] = lines[i].replace(TOKEN, (_m, key: string) => {
            if (!(key in values))
              throw new Error(`slides.md line ${i + 1}: unknown figure %{${key}} (run make deck-figures)`)
            return values[key]
          })
        }
      },
    },
  ]
})
