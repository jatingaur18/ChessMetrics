import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { resolve } from 'node:path'
export default defineConfig({
  root: 'workbench',
  publicDir: '../public',
  plugins: [react(), tailwindcss()],
  define: {
    'import.meta.env.VITE_DESKTOP': JSON.stringify('1'),
    'import.meta.env.VITE_API_URL': JSON.stringify(''),
  },
  resolve: { alias: { '/src': resolve(import.meta.dirname, 'src') } },
  build: {
    outDir: '../dist-desktop',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        workbench: resolve(import.meta.dirname, 'workbench/index.html'),
        career: resolve(import.meta.dirname, 'workbench/career.html'),
      },
    },
  },
})
