import { Flag, Layers, Loader2, Pause, Play } from 'lucide-react'
import { useEffect } from 'react'

import { formatDateTime } from '../../lib/format'
import { RISK_LEVELS, RISK_STYLES } from '../../lib/risk'
import { type Timeline, useTimelineStore } from '../../store/timeline'
import { type Arrival, groupArrivals } from './arrivals'

const STEP_MS = 650
const HOUR_MS = 3_600_000

interface Props {
  tripId: string
  startIso: string
  hours: number
  timeline: Timeline
  arrivals: Arrival[]
  status: 'loading' | 'error' | 'ready'
  /** Grid points per risk score at the current hour. */
  summary: Record<number, number> | null
}

export function TimeSlider({
  tripId,
  startIso,
  hours,
  timeline,
  arrivals,
  status,
  summary,
}: Props) {
  const maxHour = hours - 1
  const { hour, playing } = timeline

  // Playback ticks go straight to the store so the interval never captures stale state.
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => useTimelineStore.getState().advance(tripId, maxHour), STEP_MS)
    return () => clearInterval(timer)
  }, [playing, tripId, maxHour])

  const togglePlay = () => {
    if (!playing && hour >= maxHour) timeline.setHour(0)
    timeline.setPlaying(!playing)
  }

  const at = new Date(new Date(startIso).getTime() + hour * HOUR_MS).toISOString()
  const pct = (h: number) => `${(Math.min(h, maxHour) / maxHour) * 100}%`

  return (
    <div className="rounded-xl border border-slate-200 bg-white/95 p-2.5 shadow-lg backdrop-blur sm:p-3">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={togglePlay}
          disabled={status !== 'ready'}
          aria-label={playing ? 'Pause forecast playback' : 'Play forecast'}
          className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-600 text-white shadow-sm hover:bg-blue-700 focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:outline-none disabled:bg-slate-300"
        >
          {playing ? <Pause className="size-4" /> : <Play className="ml-0.5 size-4" />}
        </button>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-900" aria-live="polite">
            Forecast T+{hour} h
            <span className="block text-xs font-normal text-slate-500 sm:ml-2 sm:inline sm:text-sm">
              {formatDateTime(at)}
            </span>
          </p>
          <StatusLine status={status} summary={summary} />
        </div>
        <label className="flex shrink-0 cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-600">
          <input
            type="checkbox"
            checked={timeline.showHeatmap}
            onChange={(event) => timeline.setShowHeatmap(event.target.checked)}
            className="size-3.5 accent-blue-600"
          />
          <Layers className="size-3.5" aria-hidden />
          Heatmap
        </label>
      </div>

      <div className="relative mt-1.5 pt-5 pb-5 sm:mt-2">
        <input
          type="range"
          min={0}
          max={maxHour}
          step={1}
          value={hour}
          onChange={(event) => {
            timeline.setPlaying(false)
            timeline.setHour(Number(event.target.value))
          }}
          aria-label="Hours after departure"
          aria-valuetext={`T plus ${hour} hours, ${formatDateTime(at)}`}
          className="w-full cursor-pointer accent-blue-600"
        />
        {/* Hour ticks */}
        <div
          className="pointer-events-none absolute inset-x-0 bottom-0 text-[10px] text-slate-500"
          aria-hidden
        >
          {[0, 12, 24, 36, 48]
            .filter((h) => h <= maxHour)
            .map((h) => (
              <span key={h} className="absolute -translate-x-1/2" style={{ left: pct(h) }}>
                {h}h
              </span>
            ))}
        </div>
        {/* When each route's truck arrives; close arrivals share one flag. */}
        <div className="pointer-events-none absolute inset-x-0 top-0 h-4" aria-hidden>
          {groupArrivals(arrivals, maxHour).map((group) => (
            <span
              key={group.routeIds.join('')}
              className={`absolute flex -translate-x-1/2 items-center gap-0.5 rounded px-1 text-[10px] leading-4 font-semibold text-white ${
                group.includesRecommended ? 'bg-emerald-700' : 'bg-slate-700'
              }`}
              style={{ left: pct(group.hour) }}
              title={`Arrival: Route ${group.routeIds.join(', Route ')}`}
            >
              <Flag className="size-2.5" />
              {group.routeIds.join('·')}
            </span>
          ))}
        </div>
      </div>
    </div>
  )
}

function StatusLine({ status, summary }: Pick<Props, 'status' | 'summary'>) {
  if (status === 'loading') {
    return (
      <p className="flex items-center gap-1 text-xs text-slate-500">
        <Loader2 className="size-3 animate-spin" aria-hidden />
        Loading the corridor forecast…
      </p>
    )
  }
  if (status === 'error') {
    return (
      <p className="text-xs text-red-600">Heatmap unavailable right now; routes are unaffected.</p>
    )
  }
  const hazards = RISK_LEVELS.slice(1)
    .map((level, i) => ({ level, count: summary?.[i + 1] ?? 0 }))
    .filter((h) => h.count > 0)
  return (
    <p className="truncate text-xs text-slate-500">
      {hazards.length === 0
        ? 'No hazardous weather in the corridor at this hour'
        : hazards.map((h, i) => (
            <span key={h.level} className="inline-flex items-center gap-1">
              {i > 0 && <span className="mx-0.5">·</span>}
              <span
                className="inline-block size-2 rounded-full"
                style={{ backgroundColor: RISK_STYLES[h.level].color }}
                aria-hidden
              />
              <span className="font-medium text-slate-700">
                {h.count} {RISK_STYLES[h.level].label}
              </span>
            </span>
          ))}
      {hazards.length > 0 && ' areas'}
    </p>
  )
}
