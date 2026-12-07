import type { RiskLevelName } from '../api/types'
import { RISK_STYLES } from '../lib/risk'

interface Props {
  level: RiskLevelName
  size?: 'sm' | 'md'
}

export function RiskBadge({ level, size = 'sm' }: Props) {
  const style = RISK_STYLES[level]
  return (
    <span
      className={`inline-flex items-center rounded-full font-semibold whitespace-nowrap ${
        size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'
      }`}
      style={{ backgroundColor: style.color, color: style.text }}
    >
      {style.label}
    </span>
  )
}
