import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// In development the browser talks to Vite only; Vite forwards /api to Django,
// so no CORS setup is needed locally.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  build: {
    // The map library is one large piece. It is already loaded on its own,
    // after the form is on screen, so its size is expected.
    chunkSizeWarningLimit: 1100,
  },
  test: {
    environment: 'jsdom',
    // Times are shown in the viewer's zone; pin one so the tests read the same everywhere.
    env: { TZ: 'America/Denver' },
    setupFiles: './src/test/setup.ts',
    restoreMocks: true,
    unstubGlobals: true,
  },
})
