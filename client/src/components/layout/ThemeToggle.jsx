import { Moon, Sun } from 'lucide-react'
import { applyTheme, useTheme } from '../../state/theme.js'

/** One-click light/dark switch (the full palette chooser is ThemePicker). */
export default function ThemeToggle() {
  const { effective } = useTheme()
  const next = effective === 'dark' ? 'light' : 'dark'
  return (
    <button
      type="button"
      className="btn btn-icon"
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      onClick={() => applyTheme(next)}
    >
      {effective === 'dark' ? <Sun className="w-4 h-4" aria-hidden="true" /> : <Moon className="w-4 h-4" aria-hidden="true" />}
    </button>
  )
}
