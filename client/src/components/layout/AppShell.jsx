import { useEffect, useState } from 'react'
import { Navigate, NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BookMarked,
  Crown,
  Layers,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Microscope,
  Puzzle,
  Swords,
  Target,
  Timer,
  TriangleAlert,
  X,
  Zap,
} from 'lucide-react'
import { useLogout, useMe } from '../../api/hooks.js'
import PlayerProvider from '../../state/PlayerProvider.jsx'
import PlayerSwitcher from './PlayerSwitcher.jsx'
import ThemePicker from './ThemePicker.jsx'
import ThemeToggle from './ThemeToggle.jsx'
import SyncBanner from './SyncBanner.jsx'
import { ErrorState, Loading } from '../ui/States.jsx'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/games', label: 'Games', icon: Swords },
  { to: '/analysis', label: 'Analysis board', icon: Microscope },
  { to: '/practice', label: 'Practice', icon: Puzzle },
  { to: '/plan', label: 'Plan', icon: ListChecks },
  { section: 'Insights' },
  { to: '/openings', label: 'Openings', icon: BookMarked },
  { to: '/phases', label: 'Phases', icon: Layers },
  { to: '/tactics', label: 'Tactics', icon: Zap },
  { to: '/endgames', label: 'Endgames', icon: Crown },
  { to: '/time', label: 'Time', icon: Timer },
  { to: '/mistakes', label: 'Mistakes', icon: TriangleAlert },
]

function NavItems({ onNavigate }) {
  return (
    <ul className="space-y-px">
      {NAV.map((item) =>
        item.section ? (
          <li key={item.section} className="app-nav-section eyebrow">
            {item.section}
          </li>
        ) : (
          <li key={item.to}>
            <NavLink to={item.to} end={item.end} onClick={onNavigate} className="app-nav-link">
              <item.icon className="w-4 h-4 shrink-0" aria-hidden="true" strokeWidth={1.75} />
              {item.label}
            </NavLink>
          </li>
        ),
      )}
    </ul>
  )
}

export function Brand() {
  return (
    <span className="flex items-center gap-2.5 font-semibold tracking-tight text-fg text-[0.95rem]">
      <span className="app-brand-mark"><Target className="w-4 h-4" aria-hidden="true" strokeWidth={2} /></span>
      ChessMetrics
    </span>
  )
}

export default function AppShell({desktop=false}) {
  const me = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  if (me.isPending) return <Loading label="Loading your account…" className="min-h-screen" />
  if (me.isError) {
    if (me.error?.status === 401) return <Navigate to="/connect" replace />
    return <ErrorState error={me.error} onRetry={me.refetch} className="min-h-screen" />
  }

  const doLogout = () => logout.mutate(undefined, { onSettled: () => navigate('/connect', { replace: true }) })

  return (
    <PlayerProvider me={me.data}>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 btn z-50 bg-card">
        Skip to content
      </a>
      <div className="min-h-screen lg:grid lg:grid-cols-[15rem_1fr]">
        {/* Desktop sidebar */}
        <aside className="app-sidebar hidden lg:flex flex-col h-screen sticky top-0">
          <div className="px-5 h-16 flex items-center">
            <Brand />
          </div>
          <div className="px-3 pb-2">
            <PlayerSwitcher />
          </div>
          <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-2">
            <NavItems />
          </nav>
          <div className="p-3 border-t border-line space-y-2">
            <ThemePicker placement="up" />
            <button type="button" className="btn btn-ghost w-full justify-start text-fg3" onClick={doLogout}>
              <LogOut className="w-4 h-4" aria-hidden="true" strokeWidth={1.75} /> {desktop?'Manage players':'Log out'}
            </button>
          </div>
        </aside>

        {/* Mobile top bar */}
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between gap-2 px-3 h-14 bg-app/90 backdrop-blur border-b border-line">
          <button
            type="button"
            className="btn btn-icon btn-ghost"
            aria-label={open ? 'Close menu' : 'Open menu'}
            aria-expanded={open}
            aria-controls="mobile-nav"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? <X className="w-5 h-5" aria-hidden="true" /> : <Menu className="w-5 h-5" aria-hidden="true" />}
          </button>
          <Brand />
          <div className="flex items-center gap-1">
            <ThemeToggle />
            <ThemePicker placement="down" align="right" compact />
          </div>
        </header>
        {open && (
          <div id="mobile-nav" className="lg:hidden fixed inset-0 top-14 z-20 bg-app overflow-y-auto">
            <div className="p-3 border-b border-line">
              <PlayerSwitcher />
            </div>
            <nav aria-label="Main" className="p-3">
              <NavItems onNavigate={() => setOpen(false)} />
            </nav>
            <div className="p-3 border-t border-line">
              <button type="button" className="btn w-full" onClick={doLogout}>
                <LogOut className="w-4 h-4" aria-hidden="true" /> {desktop?'Manage players':'Log out'}
              </button>
            </div>
          </div>
        )}

        <main id="main" className="app-main min-w-0 w-full">
          <SyncBanner />
          <Outlet />
        </main>
      </div>
    </PlayerProvider>
  )
}
