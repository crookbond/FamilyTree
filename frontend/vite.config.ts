import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// `npm run dev` talks to the production backend (port 5000, your real family tree).
// `npm run dev:test` uses .env.test: port 3001, backend on 5001 with the test database.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    // '/' normally; VITE_BASE_PATH=/familytree/ builds it to live under that path on a shared domain
    base: env.VITE_BASE_PATH || '/',
    plugins: [react()],
    server: {
      host: '0.0.0.0',
      port: Number(env.DEV_PORT || 3000),
      strictPort: true,
      proxy: {
        '/api': {
          target: env.API_PROXY_TARGET || 'http://localhost:5000',
          changeOrigin: true,
        },
      },
    },
  }
})
