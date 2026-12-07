import { AlertTriangle, CloudLightning, Loader2, RotateCcw, Scale, Timer } from 'lucide-react'

import { ApiError } from '../../api/client'
import { RiskLegend } from '../../components/RiskLegend'
import { useElapsedSeconds } from '../../lib/hooks'

const STEPS = [
  { after: 0, text: 'Finding truck routes for your load…' },
  { after: 2, text: 'Placing checkpoints and forecasting weather at each ETA…' },
  { after: 5, text: 'Scoring risk and ranking routes…' },
]

/** Honest progress while the planner works (long trips take ~6 s, mostly routing). */
export function PlanningProgress() {
  const elapsed = useElapsedSeconds(true)
  const step = [...STEPS].reverse().find((s) => elapsed >= s.after) ?? STEPS[0]!
  return (
    <div className="space-y-3" role="status" aria-live="polite">
      <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
        <Loader2 className="size-4 animate-spin text-blue-600" aria-hidden />
        {step.text}
      </div>
      <p className="text-xs text-slate-500">
        {elapsed}s · long-haul trips usually take 5–10 seconds.
      </p>
      {[0, 1, 2].map((i) => (
        <div
          key={i}
          className="h-36 motion-safe:animate-pulse rounded-xl bg-slate-200/70"
          aria-hidden
        />
      ))}
    </div>
  )
}

export function ErrorPanel({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const apiError = error instanceof ApiError ? error : null
  const title =
    apiError?.status === 422
      ? 'No truck route found'
      : apiError?.status === 404
        ? 'Trip not found'
        : (apiError?.problem?.title ?? 'Something went wrong')
  const detail =
    apiError?.status === 404
      ? 'This trip link is invalid or the trip was removed. Plan a new trip above.'
      : apiError?.status === 400
        ? 'Please check the highlighted fields.'
        : error instanceof Error
          ? error.message
          : 'Unexpected error.'
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900"
    >
      <p className="flex items-center gap-2 font-semibold">
        <AlertTriangle className="size-4" aria-hidden />
        {title}
      </p>
      <p className="mt-1 text-red-800">{detail}</p>
      {apiError?.isTransient && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-white px-3 py-1.5 text-xs font-semibold text-red-800 ring-1 ring-red-200 hover:bg-red-100"
        >
          <RotateCcw className="size-3.5" aria-hidden />
          Try again
        </button>
      )}
    </div>
  )
}

export function Warnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null
  return (
    <ul className="space-y-2" aria-label="Warnings">
      {warnings.map((warning) => (
        <li
          key={warning}
          className="flex gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
        >
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          {warning}
        </li>
      ))}
    </ul>
  )
}

export function EmptyState() {
  return (
    <div className="space-y-4 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-4 text-sm text-slate-600">
      <p className="font-medium text-slate-800">How Routecast picks a route</p>
      <ul className="space-y-2.5 text-xs leading-relaxed">
        <li className="flex gap-2">
          <Timer className="mt-0.5 size-4 shrink-0 text-blue-600" aria-hidden />
          Three truck routes are checked with weather forecast for the hour you will actually reach
          each checkpoint.
        </li>
        <li className="flex gap-2">
          <CloudLightning className="mt-0.5 size-4 shrink-0 text-blue-600" aria-hidden />
          Wind, rain and snow are rated from Low to No Travel; the worst one sets the
          checkpoint&apos;s risk.
        </li>
        <li className="flex gap-2">
          <Scale className="mt-0.5 size-4 shrink-0 text-blue-600" aria-hidden />
          Heavy loads raise wind risk: over 30,000 lb in 45+ mph winds is No Travel.
        </li>
      </ul>
      <p className="text-xs">
        The safest route has the fewest severe miles, then fewest high-risk miles, then the lowest
        average risk; travel time breaks ties.
      </p>
      <RiskLegend />
    </div>
  )
}
