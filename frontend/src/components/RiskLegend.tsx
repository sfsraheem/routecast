import { RISK_LEVELS, RISK_STYLES } from '../lib/risk'

export function RiskLegend({ className = '' }: { className?: string }) {
  return (
    <ul
      className={`flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-700 ${className}`}
      aria-label="Risk legend"
    >
      {[...RISK_LEVELS, 'UNKNOWN' as const].map((level) => (
        <li key={level} className="flex items-center gap-1.5">
          <span
            className="inline-block h-2.5 w-5 rounded-full"
            style={{ backgroundColor: RISK_STYLES[level].color }}
            aria-hidden
          />
          {RISK_STYLES[level].label}
        </li>
      ))}
    </ul>
  )
}
