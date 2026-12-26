// Generates src/themes.generated.css: 8 palettes x (light, dark) design tokens.
//
//   node scripts/gen-themes.mjs          # write the CSS + print a contrast report
//
// Each palette is the 4 colours of a colorhunt palette, darkest first (c1..c4).
// Tokens are derived by rule, then every text/accent token is nudged toward
// white (dark mode) or black (light mode) until it meets its WCAG contrast
// target on the card surface, so all 16 variants stay readable.
//
// Chart series use the validated categorical hues from the dataviz reference
// palette (blue, orange, aqua, yellow, magenta; stepped per mode): the palettes
// themselves are too low-chroma to tell series apart, especially with CVD.
import { writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { PALETTES } from '../src/state/palettes.js'

export { PALETTES }

const SERIES = {
  light: ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4'],
  dark: ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181'],
}
const WHITE = '#ffffff'
const BLACK = '#000000'

// ---------------------------------------------------------------- colour math
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))
const hex = (c) => '#' + c.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, '0')).join('')
/** a -> b by t (0 = a, 1 = b) in sRGB. */
const mix = (a, b, t) => hex(rgb(a).map((v, i) => v + (rgb(b)[i] - v) * t))
const lum = (h) => {
  const [r, g, b] = rgb(h).map((v) => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
export const contrast = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}
/** Move `fg` toward `toward` until it reaches `min` contrast on `bg`. */
function ensure(fg, bg, min, toward) {
  let c = fg
  for (let t = 0; contrast(c, bg) < min && t <= 1; t += 0.02) c = mix(fg, toward, t)
  return c
}

/** ensure() a floor, then pull back toward `bg` while contrast is above `max` (keeps hierarchy). */
function fit(fg, bg, min, max, toward) {
  let c = ensure(fg, bg, min, toward)
  const start = c
  for (let t = 0.02; contrast(c, bg) > max && t <= 1; t += 0.02) {
    const next = mix(start, bg, t)
    if (contrast(next, bg) < min) break
    c = next
  }
  return c
}

// ---------------------------------------------------------------- tokens
function darkTokens([c1, c2, c3, c4]) {
  const card = c1
  const textSecondary = fit(mix(c4, WHITE, 0.25), card, 7, 11, WHITE)
  const accent = ensure(c4, card, 4.5, WHITE)
  const boardLight = mix(c4, WHITE, 0.45)
  return {
    'bg-app': mix(c1, BLACK, 0.22),
    'bg-sidebar': mix(c1, BLACK, 0.22),
    'bg-card': card,
    'bg-inset': mix(c1, BLACK, 0.34),
    'bg-track': mix(c1, c3, 0.24),
    'bg-hover': mix(c1, c3, 0.14),
    'border-subtle': mix(c1, c3, 0.3),
    'border-active': mix(c1, c3, 0.58),
    'text-primary': ensure(mix(c4, WHITE, 0.7), card, 12, WHITE),
    'text-secondary': textSecondary,
    'text-muted': fit(mix(textSecondary, card, 0.35), card, 4.6, 6.5, WHITE),
    accent,
    'accent-fg': ensure(c1, accent, 4.5, BLACK),
    'accent-soft': mix(card, accent, 0.14),
    'focus-ring': accent,
    win: ensure('#5fbf8a', card, 4.5, WHITE),
    loss: ensure('#ee7b73', card, 4.5, WHITE),
    draw: fit(mix(textSecondary, card, 0.35), card, 4.6, 6.5, WHITE),
    ...series('dark'),
    'chart-white-area': mix(c4, WHITE, 0.6),
    'chart-black-area': mix(c1, BLACK, 0.34),
    'chart-grid': mix(c1, c3, 0.3),
    'chart-axis': mix(c1, c3, 0.58),
    'chart-text': fit(mix(textSecondary, card, 0.35), card, 4.6, 6.5, WHITE),
    'board-light': boardLight,
    'board-dark': mix(c3, boardLight, 0.12),
  }
}

function lightTokens([c1, c2, c3, c4]) {
  const card = mix(c4, WHITE, 0.92)
  const accent = ensure(c3, card, 4.6, BLACK)
  const boardLight = mix(c4, WHITE, 0.45)
  return {
    'bg-app': mix(c4, WHITE, 0.8),
    'bg-sidebar': mix(c4, WHITE, 0.8),
    'bg-card': card,
    'bg-inset': mix(c4, WHITE, 0.7),
    'bg-track': mix(c3, WHITE, 0.85),
    'bg-hover': mix(c3, WHITE, 0.91),
    'border-subtle': mix(c3, WHITE, 0.78),
    'border-active': mix(c3, WHITE, 0.55),
    'text-primary': ensure(c1, card, 13, BLACK),
    'text-secondary': fit(mix(c1, c3, 0.35), card, 7, 11, BLACK),
    'text-muted': fit(mix(c1, c3, 0.7), card, 4.6, 6.5, BLACK),
    accent,
    'accent-fg': ensure(card, accent, 4.5, WHITE),
    'accent-soft': mix(card, accent, 0.1),
    'focus-ring': accent,
    win: ensure('#23794a', card, 4.6, BLACK),
    loss: ensure('#bf3f3a', card, 4.6, BLACK),
    draw: fit(mix(c1, c3, 0.7), card, 4.6, 6.5, BLACK),
    ...series('light'),
    'chart-white-area': mix(c4, WHITE, 0.88),
    'chart-black-area': mix(c1, c3, 0.3),
    'chart-grid': mix(c3, WHITE, 0.82),
    'chart-axis': mix(c3, WHITE, 0.55),
    'chart-text': fit(mix(c1, c3, 0.7), card, 4.6, 6.5, BLACK),
    'board-light': boardLight,
    'board-dark': mix(c3, boardLight, 0.12),
  }
}

function series(mode) {
  return Object.fromEntries(SERIES[mode].map((c, i) => [`chart-${i + 1}`, c]))
}

// ---------------------------------------------------------------- output
const block = (sel, scheme, t) =>
  `${sel} {\n  color-scheme: ${scheme};\n${Object.entries(t).map(([k, v]) => `  --${k}: ${v};`).join('\n')}\n}\n`

export function build() {
  let css = '/* GENERATED by scripts/gen-themes.mjs - edit the script, not this file. */\n\n'
  const report = []
  for (const p of PALETTES) {
    const L = lightTokens(p.colors)
    const D = darkTokens(p.colors)
    const sel = `:root[data-palette="${p.id}"]`
    // Default (and the first palette when no attribute is set yet) = light.
    css += block(p.id === PALETTES[0].id ? `:root, ${sel}` : sel, 'light', L)
    css += block(`${sel}[data-theme="dark"]`, 'dark', D)
    css += `@media (prefers-color-scheme: dark) {\n${block(`  ${sel}:not([data-theme="light"])`, 'dark', D)}}\n\n`
    for (const [mode, t] of [['light', L], ['dark', D]]) {
      const c = (k) => contrast(t[k], t['bg-card']).toFixed(1)
      report.push({ palette: p.id, mode, text: c('text-primary'), secondary: c('text-secondary'),
                    muted: c('text-muted'), accent: c('accent'), 'accent-fg': contrast(t['accent-fg'], t.accent).toFixed(1),
                    win: c('win'), loss: c('loss') })
    }
  }
  return { css, report }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { css, report } = build()
  const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'src', 'themes.generated.css')
  writeFileSync(out, css)
  console.table(report)
  console.log(`wrote ${out}`)
}
