import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './index.css'
import App from './App.jsx'
import { getStoredPalette, getStoredTheme } from './state/theme.js'

// index.html already applied these before paint; repeat in case that script was blocked.
const theme = getStoredTheme()
if (theme) document.documentElement.setAttribute('data-theme', theme)
document.documentElement.setAttribute('data-palette', getStoredPalette())

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Don't retry client errors (401/403/404...); retry network/5xx twice.
      retry: (count, err) => !(err?.status >= 400 && err?.status < 500) && count < 2,
      refetchOnWindowFocus: false,
    },
  },
})

async function boot() {
  // Dev-only fixture mode. The literal comparison is replaced at build time,
  // so the mock chunk is not emitted in normal builds.
  if (import.meta.env.VITE_MOCK === '1') {
    const { installMock } = await import('./api/mock/index.js')
    installMock()
  }
  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </StrictMode>,
  )
}

boot()
