// Dashboard build and dev server. `npm run build` writes dist/, which the
// control app serves. `npm run dev` (run by `just control`) serves the page with
// hot reload on control_port - 1 and passes /api on to the control app.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import settings from '../../../settings.json' with { type: 'json' }

const control = `http://127.0.0.1:${settings.control_port}`
const devPort = settings.control_port - 1 // dev: 8795
const devOrigins = [`http://127.0.0.1:${devPort}`, `http://localhost:${devPort}`]

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: devPort,
    strictPort: true,
    proxy: {
      '/api': {
        target: control,
        // The control app takes POSTs only from its own origin; the dev page is
        // that origin's stand-in. Other origins pass through unchanged and are refused.
        configure: (proxy) => {
          proxy.on('proxyReq', (req) => {
            if (devOrigins.includes(String(req.getHeader('origin')))) req.setHeader('origin', control)
          })
        },
      },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
