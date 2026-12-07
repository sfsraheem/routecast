import { useMemo } from 'react'

import { useHeatmap } from '../../api/queries'
import type { Trip } from '../../api/types'
import { type RouteGeometry, truckPoints } from '../../lib/geo'
import { heatmapFeatures, hourSummary } from '../../lib/heatmap'
import { useTimeline } from '../../store/timeline'
import type { HeatmapOverlay } from '../map/TripMap'
import type { Arrival } from './arrivals'

const HOUR_MS = 3_600_000
const DEFAULT_HOURS = 49

/**
 * Everything the map and slider need for "time T after departure": the heatmap
 * overlay for that hour, where each truck is, and when each route arrives.
 *
 * Expensive work (GeoJSON for every grid point and hour) runs once per heatmap;
 * a slider move only recomputes three truck positions.
 */
export function useForecastTimeline(trip: Trip | null, geometries: RouteGeometry[]) {
  const timeline = useTimeline(trip?.id ?? null)
  const heatmapQuery = useHeatmap(trip?.id ?? null)
  const heatmap = heatmapQuery.data ?? null

  const features = useMemo(() => (heatmap ? heatmapFeatures(heatmap) : null), [heatmap])

  // Hour 0 is departure floored to the hour (the API's heatmap start).
  const startMs = useMemo(() => {
    if (heatmap) return new Date(heatmap.start_at).getTime()
    if (!trip) return 0
    const d = new Date(trip.request.departure_at)
    d.setUTCMinutes(0, 0, 0)
    return d.getTime()
  }, [heatmap, trip])
  const hours = heatmap?.hours ?? DEFAULT_HOURS
  const hour = timeline?.hour ?? 0

  const departureMs = trip ? new Date(trip.request.departure_at).getTime() : 0
  const secondsAfterDeparture = (startMs + hour * HOUR_MS - departureMs) / 1000
  const trucks = useMemo(
    () => (geometries.length ? truckPoints(geometries, secondsAfterDeparture) : null),
    [geometries, secondsAfterDeparture],
  )

  const arrivals: Arrival[] = useMemo(
    () =>
      trip?.routes.map((r) => ({
        routeId: r.id,
        hour: (departureMs + r.duration_s * 1000 - startMs) / HOUR_MS,
        recommended: r.recommended,
      })) ?? [],
    [trip, departureMs, startMs],
  )

  const overlay: HeatmapOverlay | null =
    features && heatmap && timeline
      ? { data: features, spacingDeg: heatmap.spacing_deg, hour, visible: timeline.showHeatmap }
      : null

  const summary = useMemo(() => (heatmap ? hourSummary(heatmap, hour) : null), [heatmap, hour])
  const status: 'loading' | 'error' | 'ready' = heatmapQuery.isError
    ? 'error'
    : heatmap
      ? 'ready'
      : 'loading'

  return {
    timeline,
    overlay,
    trucks,
    arrivals,
    summary,
    status,
    startIso: new Date(startMs).toISOString(),
    hours,
  }
}
