import { ArrowRight } from 'lucide-react'

import type { Trip } from '../../api/types'
import { formatDateTime, formatPounds } from '../../lib/format'
import type { TripSelection } from '../../store/selection'
import { CheckpointTable } from './CheckpointTable'
import { RouteCard } from './RouteCard'
import { Warnings } from './StatusPanels'

interface Props {
  trip: Trip
  selection: TripSelection
}

export function TripResults({ trip, selection }: Props) {
  const selected = trip.routes.find((r) => r.id === selection.routeId) ?? trip.routes[0]!
  const { request } = trip
  return (
    <div className="space-y-4">
      <div>
        <h2 className="flex flex-wrap items-center gap-1.5 text-sm font-semibold text-slate-900">
          {request.origin.label}
          <ArrowRight className="size-3.5 text-slate-400" aria-label="to" />
          {request.destination.label}
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Departs {formatDateTime(request.departure_at)} · {formatPounds(request.load_weight_lb)}{' '}
          load · checkpoints every {trip.interval_mi} mi
        </p>
      </div>

      <Warnings warnings={trip.warnings} />

      <section aria-label="Route options" className="space-y-2.5">
        {trip.routes.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            selected={route.id === selected.id}
            onSelect={() => selection.selectRoute(route.id)}
          />
        ))}
      </section>

      <section aria-labelledby="checkpoints-heading" className="space-y-2">
        <h3
          id="checkpoints-heading"
          className="text-xs font-semibold tracking-wide text-slate-500 uppercase"
        >
          Checkpoints · {selected.label}
        </h3>
        <CheckpointTable
          route={selected}
          selectedIndex={selection.checkpointIndex}
          onSelect={(index) => selection.selectCheckpoint(selected.id, index, true)}
        />
      </section>
    </div>
  )
}
