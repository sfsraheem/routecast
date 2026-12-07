import Map from 'react-map-gl/maplibre'

import { RISK_LEVELS, RISK_STYLES } from './lib/risk'

// Free vector basemap, no API key (docs/PLAN.md D4).
const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const CONTINENTAL_US = { longitude: -96, latitude: 39, zoom: 3.6 }

// Phase 0 shell: proves the map stack renders. Real panels arrive in Phase 4.
export default function App() {
  return (
    <div className="flex h-full flex-col bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
        <h1 className="text-lg font-semibold tracking-tight">Routecast</h1>
        <ul className="flex gap-3 text-xs" aria-label="Risk legend">
          {RISK_LEVELS.map((level) => (
            <li key={level} className="flex items-center gap-1">
              <span
                className="inline-block size-3 rounded-sm"
                style={{ backgroundColor: RISK_STYLES[level].color }}
                aria-hidden
              />
              {RISK_STYLES[level].label}
            </li>
          ))}
        </ul>
      </header>
      <main className="relative flex-1">
        <Map initialViewState={CONTINENTAL_US} mapStyle={BASEMAP_STYLE} />
      </main>
    </div>
  )
}
