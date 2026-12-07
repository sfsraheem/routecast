import { CloudSun, ExternalLink } from 'lucide-react'
import { lazy, Suspense, useMemo } from 'react'

import { ApiError } from './api/client'
import { usePlanTrip, useTrip } from './api/queries'
import type { Trip, TripCreate } from './api/types'
import { ErrorBoundary } from './components/ErrorBoundary'
import { RiskLegend } from './components/RiskLegend'
import { TimeSlider } from './features/heatmap/TimeSlider'
import { useForecastTimeline } from './features/heatmap/useForecastTimeline'
import { EmptyState, ErrorPanel, PlanningProgress } from './features/routes/StatusPanels'
import { TripResults } from './features/routes/TripResults'
import { TripForm } from './features/trip-form/TripForm'
import {
  defaultFormValues,
  serverFieldErrors,
  type TripFormValues,
} from './features/trip-form/validation'
import { toLocalInputValue } from './lib/format'
import { cumulativeMiles, type RouteGeometry } from './lib/geo'
import { useTripIdParam } from './lib/hooks'
import { decodePolyline } from './lib/polyline'
import { type TripSelection, useTripSelection } from './store/selection'

// The map (MapLibre, ~1 MB) loads in its own chunk so the form is usable immediately.
const TripMap = lazy(() => import('./features/map/TripMap'))

export default function App() {
  const [tripId, setTripId] = useTripIdParam()
  const tripQuery = useTrip(tripId)
  const plan = usePlanTrip()
  const trip = plan.isPending ? null : (tripQuery.data ?? null)

  const geometries = useMemo(() => (trip ? decodeRoutes(trip) : []), [trip])
  const selection = useTripSelection(trip)

  const submit = (body: TripCreate) => {
    plan.mutate(body, { onSuccess: (created) => setTripId(created.id) })
  }
  const serverErrors =
    plan.error instanceof ApiError ? serverFieldErrors(plan.error.fieldErrors) : {}

  return (
    <div className="flex h-full flex-col bg-slate-100 text-slate-900">
      <header className="flex items-center justify-between gap-4 border-b border-slate-800 bg-slate-900 px-4 py-2.5 text-white">
        <div className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-lg bg-blue-600">
            <CloudSun className="size-5" aria-hidden />
          </span>
          <div>
            <h1 className="text-base leading-tight font-semibold tracking-tight">Routecast</h1>
            <p className="text-[11px] leading-tight text-slate-300">Weather-aware truck routing</p>
          </div>
        </div>
        <a
          href="/api/docs/"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-white"
        >
          API docs <ExternalLink className="size-3" aria-hidden />
        </a>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="relative order-2 min-h-0 flex-1 overflow-y-auto border-slate-200 bg-white md:order-1 md:w-[420px] md:flex-none md:border-r">
          <div className="space-y-5 p-4">
            <TripForm
              key={trip?.id ?? 'new'}
              initialValues={trip ? formValuesFrom(trip) : defaultFormValues()}
              pending={plan.isPending}
              serverErrors={serverErrors}
              onSubmit={submit}
            />
            <Results
              trip={trip}
              selection={selection}
              planning={plan.isPending}
              error={plan.error ?? (tripId && tripQuery.isError ? tripQuery.error : null)}
              loadingTrip={tripId !== null && tripQuery.isPending}
              onRetry={() => plan.variables && submit(plan.variables)}
            />
          </div>
        </aside>

        <main className="relative order-1 h-[52vh] shrink-0 md:order-2 md:h-auto md:flex-1">
          <MapPanel trip={trip} geometries={geometries} selection={selection} />
          <div className="pointer-events-none absolute top-2 left-2 max-w-[calc(100%-4rem)] rounded-lg bg-white/90 px-2.5 py-1.5 shadow-sm backdrop-blur">
            <RiskLegend />
          </div>
        </main>
      </div>
    </div>
  )
}

/**
 * The map plus the forecast slider. The slider's hour lives here so that moving it
 * re-renders only the map and slider, never the sidebar's cards and tables.
 */
function MapPanel({
  trip,
  geometries,
  selection,
}: {
  trip: Trip | null
  geometries: RouteGeometry[]
  selection: TripSelection | null
}) {
  const forecast = useForecastTimeline(trip, geometries)
  return (
    <>
      <ErrorBoundary fallback={() => <MapUnavailable />}>
        <Suspense
          fallback={<div className="absolute inset-0 bg-slate-200 motion-safe:animate-pulse" />}
        >
          <TripMap
            trip={trip}
            geometries={geometries}
            selection={selection}
            heatmap={forecast.overlay}
            trucks={forecast.trucks}
          />
        </Suspense>
      </ErrorBoundary>
      {trip && forecast.timeline && (
        <div className="absolute inset-x-2 bottom-10 md:right-auto md:bottom-9 md:left-3 md:w-[min(36rem,calc(100%-6rem))]">
          <TimeSlider
            tripId={trip.id}
            startIso={forecast.startIso}
            hours={forecast.hours}
            timeline={forecast.timeline}
            arrivals={forecast.arrivals}
            status={forecast.status}
            summary={forecast.summary}
          />
        </div>
      )}
    </>
  )
}

function MapUnavailable() {
  return (
    <div
      role="alert"
      className="absolute inset-0 grid place-items-center bg-slate-100 p-6 text-center text-sm text-slate-600"
    >
      <div className="max-w-sm space-y-1">
        <p className="font-semibold text-slate-800">The map couldn&apos;t load</p>
        <p>
          Your browser may have WebGL disabled. Routes, risk and every checkpoint are still listed
          in the panel.
        </p>
      </div>
    </div>
  )
}

function Results({
  trip,
  selection,
  planning,
  error,
  loadingTrip,
  onRetry,
}: {
  trip: Trip | null
  selection: TripSelection | null
  planning: boolean
  error: unknown
  loadingTrip: boolean
  onRetry: () => void
}) {
  if (planning) return <PlanningProgress />
  if (error) return <ErrorPanel error={error} onRetry={onRetry} />
  if (trip && selection) return <TripResults trip={trip} selection={selection} />
  if (loadingTrip) return <PlanningProgress />
  return <EmptyState />
}

function decodeRoutes(trip: Trip): RouteGeometry[] {
  return trip.routes.map((route) => {
    const coords = decodePolyline(route.geometry)
    return { route, coords, cum: cumulativeMiles(coords) }
  })
}

function formValuesFrom(trip: Trip): TripFormValues {
  const { request } = trip
  return {
    origin: request.origin,
    destination: request.destination,
    departure: toLocalInputValue(new Date(request.departure_at)),
    loadWeight: String(request.load_weight_lb),
    interval: request.sample_interval_mi
      ? (String(request.sample_interval_mi) as TripFormValues['interval'])
      : 'auto',
  }
}
