// Substitutes %{key} in slides.md (slide bodies AND speaker notes) with the formatted value
// from figures.json, which deck/scripts/figures.py builds from pipeline output.
// The PPTX builder (scripts/build_pptx.py) applies the same substitution, so slides.md stays the
// single source of truth for text and figures.json for numbers. An unknown key fails the build.
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { definePreparserSetup } from '@slidev/types'

const here = dirname(fileURLToPath(import.meta.url))
const TOKEN = /%\{([a-z0-9_]+)\}/g

export default definePreparserSetup(() => {
  const figures = JSON.parse(readFileSync(join(here, '..', 'figures.json'), 'utf8'))
  const values: Record<string, string> = figures.values
  // the worker base URL is configurable at build time: VITE_WORKER_URL=https://... npx slidev build
  values.worker_url = (process.env.VITE_WORKER_URL || process.env.WORKER_URL || '').replace(/\/$/, '')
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
