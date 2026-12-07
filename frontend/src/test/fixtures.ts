import type { Checkpoint, Place, RiskLevelName, Route, Trip } from '../api/types'

/** Google polyline encoder (test helper; the app only decodes). */
export function encodePolyline(points: [lat: number, lng: number][]): string {
  let prevLat = 0
  let prevLng = 0
  const enc = (value: number) => {
    let v = value < 0 ? ~(value << 1) : value << 1
    let out = ''
    while (v >= 0x20) {
      out += String.fromCharCode((0x20 | (v & 0x1f)) + 63)
      v >>= 5
    }
    return out + String.fromCharCode(v + 63)
  }
  return points
    .map(([lat, lng]) => {
      const la = Math.round(lat * 1e5)
      const ln = Math.round(lng * 1e5)
      const chunk = enc(la - prevLat) + enc(ln - prevLng)
      prevLat = la
      prevLng = ln
      return chunk
    })
    .join('')
}

export const CHICAGO: Place = { label: 'Chicago, IL', lat: 41.8781, lng: -87.6298 }
export const DENVER: Place = { label: 'Denver, CO', lat: 39.7392, lng: -104.9903 }

export function checkpoint(
  index: number,
  mile: number,
  covers: [number, number],
  level: RiskLevelName = 'LOW',
  overrides: Partial<Checkpoint> = {},
): Checkpoint {
  return {
    index,
    mile,
    lat: 41,
    lng: -88 - index,
    eta: new Date(Date.UTC(2026, 11, 8, 14 + index)).toISOString(),
    covers_from_mi: covers[0],
    covers_to_mi: covers[1],
    level,
    weather:
      level === 'UNKNOWN' ? null : { wind_mph: 12, gust_mph: 20, rain_in_hr: 0, snow_in_hr: 0 },
    factors: level === 'UNKNOWN' ? null : { wind: 'LOW', rain: 'LOW', snow: 'LOW' },
    drivers: [],
    load_rule: null,
    ...overrides,
  }
}

export function route(id: string, rank: number, overrides: Partial<Route> = {}): Route {
  return {
    id,
    label: `Route ${id}`,
    summary: 'via I-80 · I-76',
    rank,
    recommended: rank === 1,
    reason: `Reason for ${id}`,
    distance_mi: 100,
    duration_s: 6000 + rank * 600,
    departure_at: '2026-12-08T14:00:00Z',
    arrival_at: '2026-12-08T16:00:00Z',
    metrics: {
      no_travel_mi: 0,
      severe_mi: 0,
      high_mi: 0,
      unknown_mi: 0,
      avg_risk: 0,
      max_level: 'LOW',
    },
    geometry: encodePolyline([
      [41, -88],
      [41, -89],
      [41, -90],
    ]),
    elapsed_s: [0, 3000, 6000],
    checkpoints: [
      checkpoint(0, 0, [0, 25]),
      checkpoint(1, 50, [25, 75]),
      checkpoint(2, 100, [75, 100]),
    ],
    ...overrides,
  }
}

export function trip(overrides: Partial<Trip> = {}): Trip {
  return {
    id: '3f1c1a52-8d1e-4c34-9f5b-2b7f0c2d9e11',
    created_at: '2026-12-08T13:00:00Z',
    request: {
      origin: CHICAGO,
      destination: DENVER,
      departure_at: '2026-12-08T14:00:00Z',
      load_weight_lb: 42000,
      sample_interval_mi: null,
    },
    interval_mi: 50,
    recommended_route_id: 'B',
    warnings: [],
    routes: [route('B', 1), route('A', 2), route('C', 3)],
    ...overrides,
  }
}
