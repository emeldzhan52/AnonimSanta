import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Туннели для открытия dev-сервера из Telegram (Mini App требует HTTPS).
    allowedHosts: ['.trycloudflare.com', '.ngrok-free.app', '.ngrok.app'],
    // В dev запросы /api проксируются на backend.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
