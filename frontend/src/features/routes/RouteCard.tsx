import { CircleCheck, Clock, Flag, Gauge } from 'lucide-react'

import type { Route } from '../../api/types'
import { RiskBadge } from '../../components/RiskBadge'
import { formatDuration, formatMiles, formatShortTime } from '../../lib/format'
import { RiskStrip } from './RiskStrip'

interface Props {
  route: Route
  selected: boolean
  onSelect: () => void
}

export function RouteCard({ route, selected, onSelect }: Props) {
  const m = route.metrics
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`w-full rounded-xl border bg-white p-3.5 text-left shadow-xs transition focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:outline-none ${
        selected
          ? 'border-blue-500 ring-1 ring-blue-500'
          : 'border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="flex items-start gap-3">
        <span
          className={`grid size-8 shrink-0 place-items-center rounded-lg text-sm font-bold ${
            route.recommended ? 'bg-emerald-600 text-white' : 'bg-slate-800 text-white'
          }`}
          aria-hidden
        >
          {route.id}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h3 className="truncate text-sm font-semibold text-slate-900">
              {route.label}
              {route.summary && (
                <span className="font-normal text-slate-500"> · {route.summary}</span>
              )}
            </h3>
          </div>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3" aria-hidden />
              {formatDuration(route.duration_s)}
            </span>
            <span>{formatMiles(route.distance_mi)}</span>
            <span className="inline-flex items-center gap-1">
              <Flag className="size-3" aria-hidden />
              Arrive {formatShortTime(route.arrival_at)}
            </span>
          </div>
        </div>
        {route.recommended ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
            <CircleCheck className="size-3" aria-hidden />
            Recommended
          </span>
        ) : (
          <span className="shrink-0 text-xs font-medium text-slate-400">#{route.rank}</span>
        )}
      </div>

      <div className="mt-3">
        <RiskStrip route={route} />
      </div>

      <dl className="mt-3 grid grid-cols-4 gap-2 text-center">
        <Metric label="No travel" value={formatMiles(m.no_travel_mi)} alert={m.no_travel_mi > 0} />
        <Metric label="Severe+" value={formatMiles(m.severe_mi)} alert={m.severe_mi > 0} />
        <Metric label="High" value={formatMiles(m.high_mi)} />
        <Metric
          label="Avg risk"
          value={m.avg_risk === null ? '—' : m.avg_risk.toFixed(2)}
          icon={<Gauge className="size-3" aria-hidden />}
        />
      </dl>

      <div className="mt-3 flex items-start gap-2">
        <RiskBadge level={m.max_level} />
        <p className="text-xs leading-snug text-slate-600">{route.reason}</p>
      </div>
    </button>
  )
}

function Metric({
  label,
  value,
  alert = false,
  icon,
}: {
  label: string
  value: string
  alert?: boolean
  icon?: React.ReactNode
}) {
  return (
    <div className={`rounded-lg px-1 py-1.5 ${alert ? 'bg-red-50' : 'bg-slate-50'}`}>
      <dt className="flex items-center justify-center gap-1 text-[10px] font-medium tracking-wide text-slate-500 uppercase">
        {icon}
        {label}
      </dt>
      <dd className={`text-sm font-semibold ${alert ? 'text-red-700' : 'text-slate-800'}`}>
        {value}
      </dd>
    </div>
  )
}
