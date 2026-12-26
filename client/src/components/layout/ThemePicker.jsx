import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Monitor, Moon, Palette, Sun } from 'lucide-react'
import { PALETTES } from '../../state/palettes.js'
import { applyPalette, applyTheme, useTheme } from '../../state/theme.js'

const MODES = [
  { value: null, label: 'Auto', icon: Monitor },
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
]

/**
 * Colour theme + light/dark picker. Opens a popover listing the 8 palettes.
 * `placement`: where the popover opens relative to the button ('up' in the
 * sidebar footer, 'down' in top bars). `compact` shows only the icon.
 */
export default function ThemePicker({ placement = 'up', align = 'left', compact = false }) {
  const { mode, palette, effective } = useTheme()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const panelId = useId()
  const current = PALETTES.find((p) => p.id === palette) ?? PALETTES[0]
  const idx = PALETTES.indexOf(current)
  const step = (d) => applyPalette(PALETTES[(idx + d + PALETTES.length) % PALETTES.length].id)

  useEffect(() => {
    if (!open) return undefined
    const onDoc = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false)
      if (e.key === 'ArrowRight' && e.altKey) step(1)
      if (e.key === 'ArrowLeft' && e.altKey) step(-1)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  })

  const pos = `${placement === 'up' ? 'bottom-full mb-2' : 'top-full mt-2'} ${align === 'right' ? 'right-0' : 'left-0'}`

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        className={`btn ${compact ? 'btn-icon' : 'w-full justify-between'}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={`Theme: ${current.name}, ${effective}`}
        onClick={() => setOpen((o) => !o)}
      >
        {compact ? (
          <Palette className="w-4 h-4" aria-hidden="true" />
        ) : (
          <>
            <span className="flex items-center gap-2 min-w-0">
              <MiniSwatch colors={current.colors} />
              <span className="truncate">{current.name}</span>
            </span>
            {effective === 'dark' ? <Moon className="w-3.5 h-3.5" aria-hidden="true" /> : <Sun className="w-3.5 h-3.5" aria-hidden="true" />}
          </>
        )}
      </button>

      {open && (
        <div
          id={panelId}
          role="dialog"
          aria-label="Choose a theme"
          className={`absolute z-50 ${pos} w-72 surface-card p-3 shadow-[0_18px_50px_-20px_rgb(0_0_0/0.45)]`}
        >
          <div className="flex items-center justify-between mb-3">
            <p className="panel-title">Theme</p>
            <div className="flex gap-1">
              <button type="button" className="btn btn-ghost btn-icon !h-7 !w-7" onClick={() => step(-1)} aria-label="Previous theme" title="Previous (Alt+←)">
                <ChevronLeft className="w-4 h-4" aria-hidden="true" />
              </button>
              <button type="button" className="btn btn-ghost btn-icon !h-7 !w-7" onClick={() => step(1)} aria-label="Next theme" title="Next (Alt+→)">
                <ChevronRight className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 p-0.5 rounded-lg bg-inset border border-line mb-3">
            {MODES.map((m) => {
              const active = mode === m.value
              return (
                <button
                  key={m.label}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => applyTheme(m.value)}
                  className={`flex items-center justify-center gap-1.5 h-7 rounded-md text-xs font-medium transition-colors ${
                    active ? 'bg-card text-fg shadow-sm' : 'text-fg3 hover:text-fg'
                  }`}
                >
                  <m.icon className="w-3.5 h-3.5" aria-hidden="true" />
                  {m.label}
                </button>
              )
            })}
          </div>

          <ul role="radiogroup" aria-label="Colour theme" className="space-y-0.5 max-h-[22rem] overflow-y-auto">
            {PALETTES.map((p, i) => {
              const active = p.id === current.id
              return (
                <li key={p.id}>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => applyPalette(p.id)}
                    className={`w-full flex items-center gap-3 px-2 py-1.5 rounded-md text-left transition-colors ${
                      active ? 'bg-track' : 'hover:bg-hover'
                    }`}
                  >
                    <span className="num text-[0.7rem] text-fg3 w-4">{i + 1}</span>
                    <span className="swatch-row w-20 shrink-0" aria-hidden="true">
                      {p.colors.map((c) => <span key={c} style={{ backgroundColor: c }} />)}
                    </span>
                    <span className={`flex-1 text-sm ${active ? 'text-fg font-medium' : 'text-fg2'}`}>{p.name}</span>
                    {active && <Check className="w-4 h-4 text-accent" aria-hidden="true" />}
                  </button>
                </li>
              )
            })}
          </ul>
          <p className="mt-3 text-[0.7rem] leading-4 text-fg3">Saved in this browser. Alt + ← / → cycles themes.</p>
        </div>
      )}
    </div>
  )
}

function MiniSwatch({ colors }) {
  return (
    <span className="swatch-row !h-3.5 w-9 shrink-0 !rounded" aria-hidden="true">
      {colors.map((c) => <span key={c} style={{ backgroundColor: c }} />)}
    </span>
  )
}
