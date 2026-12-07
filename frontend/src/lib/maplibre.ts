import { setWorkerUrl } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

// MapLibre 6 resolves its worker relative to its own module file, which breaks
// once Vite pre-bundles or hashes that file. Let Vite bundle the worker and
// hand MapLibre the resulting URL instead (works in dev and production builds).
setWorkerUrl(workerUrl)
