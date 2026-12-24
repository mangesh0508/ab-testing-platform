import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the page runs on 5174 and hands /api calls to the Python server on 8001
export default defineConfig({
  plugins: [react()],
  server: { port: 5174, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8001' } },
  build: { chunkSizeWarningLimit: 900 },
})
