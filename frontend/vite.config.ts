import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The build lands inside the Python package, so `python -m nuqta` serves it without Node.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../nuqta/web', emptyOutDir: true, chunkSizeWarningLimit: 1200 },
  server: { host: '0.0.0.0', port: 5173, allowedHosts: true, proxy: { '/api': 'http://127.0.0.1:8317' } },
})
