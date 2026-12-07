import type { Route } from '../../api/types'
import { RISK_STYLES } from '../../lib/risk'

/**
 * The route's risk profile from origin (left) to destination (right): each
 * checkpoint's stretch of road, drawn to scale in its risk colour.
 */
export function RiskStrip({ route }: { route: Route }) {
  const total = route.distance_mi || 1
  return (
    <div
      className="flex h-2 w-full overflow-hidden rounded-full bg-slate-200"
      role="img"
      aria-label={`Risk along ${route.label}: ${describe(route)}`}
    >
      {route.checkpoints.map((cp) => (
        <div
          key={cp.index}
          className="h-full"
          style={{
            width: `${((cp.covers_to_mi - cp.covers_from_mi) / total) * 100}%`,
            backgroundColor: RISK_STYLES[cp.level].color,
          }}
          title={`Mile ${Math.round(cp.mile)}: ${RISK_STYLES[cp.level].label}`}
        />
      ))}
    </div>
  )
}

function describe(route: Route): string {
  const miles = new Map<string, number>()
  for (const cp of route.checkpoints) {
    miles.set(cp.level, (miles.get(cp.level) ?? 0) + cp.covers_to_mi - cp.covers_from_mi)
  }
  return [...miles]
    .map(
      ([level, mi]) =>
        `${Math.round(mi)} miles ${RISK_STYLES[level as keyof typeof RISK_STYLES].label}`,
    )
    .join(', ')
}
