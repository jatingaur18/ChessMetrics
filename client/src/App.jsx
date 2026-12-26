import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { setUnauthorizedHandler } from './api/client.js'
import AppShell from './components/layout/AppShell.jsx'
import { Loading } from './components/ui/States.jsx'

const ConnectPage = lazy(() => import('./pages/ConnectPage.jsx'))
const OverviewPage = lazy(() => import('./pages/OverviewPage.jsx'))
const GamesPage = lazy(() => import('./pages/GamesPage.jsx'))
const GameViewerPage = lazy(() => import('./pages/GameViewerPage.jsx'))
const OpeningsPage = lazy(() => import('./pages/OpeningsPage.jsx'))
const PhasesPage = lazy(() => import('./pages/PhasesPage.jsx'))
const EndgamesPage = lazy(() => import('./pages/EndgamesPage.jsx'))
const TimePage = lazy(() => import('./pages/TimePage.jsx'))
const TacticsPage = lazy(() => import('./pages/TacticsPage.jsx'))
const PracticePage = lazy(() => import('./pages/PracticePage.jsx'))
const PlanPage = lazy(() => import('./pages/PlanPage.jsx'))
const MistakesPage = lazy(() => import('./pages/MistakesPage.jsx'))
const AnalysisPage = lazy(() => import('./pages/AnalysisPage.jsx'))
const NotFoundPage = lazy(() => import('./pages/NotFoundPage.jsx'))

/** Route 401s from the API to /connect (except when already there). */
function UnauthorizedRedirect() {
  const navigate = useNavigate()
  const location = useLocation()
  const onConnect = location.pathname.startsWith('/connect')
  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!onConnect) navigate('/connect', { replace: true })
    })
  }, [navigate, onConnect])
  return null
}

export default function App({ router = BrowserRouter, routerProps, connect = ConnectPage, desktop = false }) {
  const Router = router
  const Connect = connect
  return (
    <Router {...routerProps}>
      <UnauthorizedRedirect />
      <Suspense fallback={<Loading className="min-h-[50vh]" />}>
        <Routes>
          <Route path="/connect" element={<Connect />} />
          <Route element={<AppShell desktop={desktop} />}>
            <Route index element={<OverviewPage />} />
            <Route path="games" element={<GamesPage />} />
            <Route path="games/:id" element={<GameViewerPage />} />
            <Route path="analysis" element={<AnalysisPage />} />
            <Route path="openings" element={<OpeningsPage />} />
            <Route path="phases" element={<PhasesPage />} />
            <Route path="endgames" element={<EndgamesPage />} />
            <Route path="time" element={<TimePage />} />
            <Route path="tactics" element={<TacticsPage />} />
            <Route path="practice" element={<PracticePage />} />
            <Route path="plan" element={<PlanPage />} />
            <Route path="mistakes" element={<MistakesPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </Suspense>
    </Router>
  )
}
