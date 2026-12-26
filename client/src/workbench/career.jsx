import { createRoot } from 'react-dom/client'
import ConnectPlayer from './ConnectPlayer.jsx'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'
import { getStoredTheme, getStoredPalette } from '../state/theme.js'
import '../index.css'
import { api } from '../api/client.js'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
})
async function boot() {
  const prefs = await api.get('/api/desktop/preferences')
  for (const [key, value] of Object.entries(prefs))
    localStorage.setItem(key, JSON.stringify(value))
  let pending = Promise.resolve()
  window.addEventListener('career-preference', ({ detail }) => {
    pending = pending
      .then(() => api.post('/api/desktop/preferences', detail))
      .catch(() => {})
  })
  const theme = getStoredTheme()
  if (theme) document.documentElement.setAttribute('data-theme', theme)
  document.documentElement.setAttribute('data-palette', getStoredPalette())

  createRoot(document.getElementById('root')).render(
    <QueryClientProvider client={queryClient}>
      <App router={MemoryRouter} connect={ConnectPlayer} desktop />
    </QueryClientProvider>
  )
}
boot().catch((error) => {
  document.getElementById('root').textContent = error.message
})
