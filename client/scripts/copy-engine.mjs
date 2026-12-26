// Copies the in-browser Stockfish build (stockfish npm package, lite single-threaded
// WASM, ~7 MB) into public/engine so Vite serves it as a static file. The worker
// loads the .wasm from the same path, so both files must sit side by side.
// Runs automatically before `npm run dev` / `npm run build`.
import { copyFileSync, existsSync, mkdirSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const src = join(root, 'node_modules', 'stockfish', 'bin')
const dest = join(root, 'public', 'engine')
const FILES = ['stockfish-18-lite-single.js', 'stockfish-18-lite-single.wasm']

if (!existsSync(src)) {
  console.warn('[copy-engine] node_modules/stockfish missing - run `npm install`. The in-browser engine will be unavailable.')
  process.exit(0)
}
mkdirSync(dest, { recursive: true })
for (const f of FILES) {
  const from = join(src, f)
  const to = join(dest, f)
  if (existsSync(to) && statSync(to).size === statSync(from).size) continue
  copyFileSync(from, to)
  console.log(`[copy-engine] ${f} -> public/engine/`)
}
