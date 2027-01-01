import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// While we build, /api goes to the backend on this computer. Online, both share one address.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': process.env.BACKEND_URL ?? 'http://127.0.0.1:9000' } },
})
