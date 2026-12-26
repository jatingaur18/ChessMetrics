import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  const target = env.API_PROXY_TARGET || 'http://localhost:5000'
  return {
    plugins: [react(), tailwindcss()],
    server: {
      // Proxy /api to Flask so the session cookie is same-origin in dev.
      // Use it by leaving VITE_API_URL empty.
      proxy: {
        '/api': { target, changeOrigin: false },
      },
    },
  }
})
