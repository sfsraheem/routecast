/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server proxies /api to Django so the browser only talks to one origin.
const apiTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  worker: { format: 'es' },
  server: {
    host: true,
    port: 5173,
    proxy: { '/api': { target: apiTarget, changeOrigin: true } },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'], // e2e/*.spec.ts belong to Playwright
    // Deterministic times in formatted output, whatever machine runs the tests.
    env: { TZ: 'UTC' },
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      // The map needs WebGL (not available in jsdom); its logic lives in lib/geo.ts,
      // which is covered. Generated API types and the entry point have no logic.
      exclude: [
        'src/**/*.test.*',
        'src/test/**',
        'src/api/schema.d.ts',
        'src/main.tsx',
        'src/lib/maplibre.ts',
        'src/features/map/TripMap.tsx',
        'src/App.tsx',
      ],
    },
  },
})
