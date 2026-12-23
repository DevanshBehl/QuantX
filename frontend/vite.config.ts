/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const API = process.env.QUANTX_API ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // The backend runs on :8000; proxying avoids CORS issues in development.
    proxy: { '/api': API },
  },
  // `vite preview` (the production build) proxies the same way; scripts/e2e.sh points it at a
  // throwaway backend with QUANTX_API.
  preview: { proxy: { '/api': API } },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
