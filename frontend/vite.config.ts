import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // В dev-режиме (npm run dev) запросы /api уходят на локальный backend.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
