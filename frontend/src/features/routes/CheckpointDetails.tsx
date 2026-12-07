import { CloudRain, CloudSnow, Scale, Wind } from 'lucide-react'

import type { Checkpoint, Hazard, HazardLevelName } from '../../api/types'
import { RiskBadge } from '../../components/RiskBadge'
import { formatDateTime, formatRate, formatWind } from '../../lib/format'

const HAZARD_LABEL: Record<Hazard, string> = { wind: 'Wind', rain: 'Rain', snow: 'Snow' }

/** Everything known about one checkpoint: ETA, weather, per-hazard levels and why. */
export function CheckpointDetails({
  checkpoint,
  routeLabel,
}: {
  checkpoint: Checkpoint
  routeLabel: string
}) {
  const { weather, factors } = checkpoint
  return (
    <div className="w-64 space-y-2 text-xs text-slate-700">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-semibold text-slate-900">
            {routeLabel} · mile {Math.round(checkpoint.mile)}
          </p>
          <p className="text-slate-500">ETA {formatDateTime(checkpoint.eta)}</p>
        </div>
        <RiskBadge level={checkpoint.level} size="md" />
      </div>

      {weather && factors ? (
        <dl className="space-y-1">
          <Row
            icon={<Wind className="size-3.5" />}
            label="Wind"
            value={formatWind(weather.wind_mph, weather.gust_mph)}
            level={factors.wind}
          />
          <Row
            icon={<CloudRain className="size-3.5" />}
            label="Rain"
            value={formatRate(weather.rain_in_hr)}
            level={factors.rain}
          />
          <Row
            icon={<CloudSnow className="size-3.5" />}
            label="Snow"
            value={formatRate(weather.snow_in_hr)}
            level={factors.snow}
          />
        </dl>
      ) : (
        <p className="text-slate-500">
          No forecast is available for this place and time, so it is excluded from the route&apos;s
          risk score.
        </p>
      )}

      {checkpoint.drivers.length > 0 && (
        <p className="text-slate-600">
          Driven by {checkpoint.drivers.map((d) => HAZARD_LABEL[d].toLowerCase()).join(' and ')}.
        </p>
      )}
      {checkpoint.load_rule && (
        <p className="flex items-start gap-1.5 rounded-md bg-amber-50 px-2 py-1.5 text-amber-900">
          <Scale className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>Load rule: {checkpoint.load_rule.description}</span>
        </p>
      )}
      <p className="text-[10px] text-slate-500">
        Covers miles {Math.round(checkpoint.covers_from_mi)}–{Math.round(checkpoint.covers_to_mi)}{' '}
        of the route
      </p>
    </div>
  )
}

function Row({
  icon,
  label,
  value,
  level,
}: {
  icon: React.ReactNode
  label: string
  value: string
  level: HazardLevelName
}) {
  return (
    <div className="flex items-center gap-2">
      <dt className="flex w-14 items-center gap-1 text-slate-500">
        <span aria-hidden>{icon}</span>
        {label}
      </dt>
      <dd className="flex-1 font-medium text-slate-800">{value}</dd>
      <dd>
        <RiskBadge level={level} />
      </dd>
    </div>
  )
}
