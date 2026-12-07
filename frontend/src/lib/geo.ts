import type { Feature, FeatureCollection, LineString, Point } from 'geojson'

import type { Route, RiskLevelName } from '../api/types'
import type { LngLat } from './polyline'

const EARTH_RADIUS_MI = 3958.7613
const toRad = (deg: number) => (deg * Math.PI) / 180

export function haversineMi([lng1, lat1]: LngLat, [lng2, lat2]: LngLat): number {
  const h =
    Math.sin(toRad(lat2 - lat1) / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lng2 - lng1) / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(h)))
}

export function cumulativeMiles(coords: LngLat[]): number[] {
  const out = [0]
  for (let i = 1; i < coords.length; i++)
    out.push(out[i - 1]! + haversineMi(coords[i - 1]!, coords[i]!))
  return out
}

/** Index of the segment containing ``d`` (binary search) and the fraction along it. */
function locate(cum: number[], d: number): [number, number] {
  if (d <= 0) return [0, 0]
  const last = cum.length - 1
  if (d >= cum[last]!) return [Math.max(0, last - 1), 1]
  let lo = 0
  let hi = last
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (cum[mid]! <= d) lo = mid
    else hi = mid
  }
  const span = cum[lo + 1]! - cum[lo]!
  return [lo, span > 0 ? (d - cum[lo]!) / span : 0]
}

export function pointAlong(coords: LngLat[], cum: number[], d: number): LngLat {
  if (coords.length === 1) return coords[0]!
  const [i, f] = locate(cum, d)
  const [x1, y1] = coords[i]!
  const [x2, y2] = coords[i + 1]!
  return [x1 + (x2 - x1) * f, y1 + (y2 - y1) * f]
}

/** The part of a line between two distances (miles from its start). */
export function sliceLine(coords: LngLat[], cum: number[], from: number, to: number): LngLat[] {
  const out: LngLat[] = [pointAlong(coords, cum, from)]
  for (let i = 0; i < coords.length; i++) {
    if (cum[i]! > from && cum[i]! < to) out.push(coords[i]!)
  }
  out.push(pointAlong(coords, cum, to))
  return out
}

export interface RouteGeometry {
  route: Route
  coords: LngLat[]
  cum: number[]
}

export interface SegmentProps {
  routeId: string
  level: RiskLevelName
}

/**
 * One line feature per checkpoint, covering the miles it "owns" (PLAN §3.7) and
 * carrying its risk level, so the map can colour each route by risk.
 * Coverage is in road miles; the display geometry is simplified, so distances
 * are scaled onto it proportionally.
 */
export function riskSegments(
  geometries: RouteGeometry[],
): FeatureCollection<LineString, SegmentProps> {
  const features: Feature<LineString, SegmentProps>[] = []
  for (const { route, coords, cum } of geometries) {
    const scale = route.distance_mi > 0 ? cum[cum.length - 1]! / route.distance_mi : 0
    for (const cp of route.checkpoints) {
      if (cp.covers_to_mi <= cp.covers_from_mi) continue
      features.push({
        type: 'Feature',
        properties: { routeId: route.id, level: cp.level },
        geometry: {
          type: 'LineString',
          coordinates: sliceLine(coords, cum, cp.covers_from_mi * scale, cp.covers_to_mi * scale),
        },
      })
    }
  }
  return { type: 'FeatureCollection', features }
}

export interface CheckpointProps {
  routeId: string
  index: number
  level: RiskLevelName
}

export function checkpointPoints(route: Route): FeatureCollection<Point, CheckpointProps> {
  return {
    type: 'FeatureCollection',
    features: route.checkpoints.map((cp) => ({
      type: 'Feature',
      properties: { routeId: route.id, index: cp.index, level: cp.level },
      geometry: { type: 'Point', coordinates: [cp.lng, cp.lat] },
    })),
  }
}

/** A label point halfway along each route ("A", "B", "C"). */
export function routeLabels(
  geometries: RouteGeometry[],
): FeatureCollection<Point, { routeId: string }> {
  return {
    type: 'FeatureCollection',
    features: geometries.map(({ route, coords, cum }) => ({
      type: 'Feature',
      properties: { routeId: route.id },
      geometry: { type: 'Point', coordinates: pointAlong(coords, cum, cum[cum.length - 1]! / 2) },
    })),
  }
}

export type Bounds = [LngLat, LngLat]

export function boundsOf(coordinateLists: LngLat[][]): Bounds | null {
  let minLng = Infinity
  let minLat = Infinity
  let maxLng = -Infinity
  let maxLat = -Infinity
  for (const coords of coordinateLists) {
    for (const [lng, lat] of coords) {
      minLng = Math.min(minLng, lng)
      minLat = Math.min(minLat, lat)
      maxLng = Math.max(maxLng, lng)
      maxLat = Math.max(maxLat, lat)
    }
  }
  return Number.isFinite(minLng)
    ? [
        [minLng, minLat],
        [maxLng, maxLat],
      ]
    : null
}

export type TruckStatus = 'waiting' | 'en-route' | 'arrived'

/**
 * Where the truck is ``seconds`` after departure, using the per-vertex travel
 * times from the API (``elapsed_s`` is aligned with the decoded geometry).
 */
export function truckPosition(
  coords: LngLat[],
  elapsed: number[],
  seconds: number,
): { position: LngLat; status: TruckStatus } {
  const last = Math.min(coords.length, elapsed.length) - 1
  if (last < 0) throw new Error('Route has no geometry')
  if (seconds <= 0) return { position: coords[0]!, status: seconds < 0 ? 'waiting' : 'en-route' }
  if (seconds >= elapsed[last]!) return { position: coords[last]!, status: 'arrived' }
  let lo = 0
  let hi = last
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (elapsed[mid]! <= seconds) lo = mid
    else hi = mid
  }
  const span = elapsed[lo + 1]! - elapsed[lo]!
  const f = span > 0 ? (seconds - elapsed[lo]!) / span : 0
  const [x1, y1] = coords[lo]!
  const [x2, y2] = coords[lo + 1]!
  return { position: [x1 + (x2 - x1) * f, y1 + (y2 - y1) * f], status: 'en-route' }
}

export interface TruckProps {
  routeId: string
  status: TruckStatus
}

export function truckPoints(
  geometries: RouteGeometry[],
  secondsAfterDeparture: number,
): FeatureCollection<Point, TruckProps> {
  return {
    type: 'FeatureCollection',
    features: geometries.map(({ route, coords }) => {
      const { position, status } = truckPosition(coords, route.elapsed_s, secondsAfterDeparture)
      return {
        type: 'Feature',
        properties: { routeId: route.id, status },
        geometry: { type: 'Point', coordinates: position },
      }
    }),
  }
}
