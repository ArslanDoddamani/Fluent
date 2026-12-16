/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const backend = `http://127.0.0.1:${process.env.FLUENT90_BACKEND_PORT || 8765}`

// The browser only talks to this dev server; /api is proxied to the local backend.
// The AI API key lives only in the backend process and is never sent to the browser.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true, host: 'localhost', proxy: { '/api': { target: backend, timeout: 600000, proxyTimeout: 600000 } } },
  preview: { port: 5173, strictPort: true, host: 'localhost', proxy: { '/api': { target: backend, timeout: 600000, proxyTimeout: 600000 } } },
  test: { environment: 'jsdom', setupFiles: ['./src/test-setup.ts'], globals: true },
})
