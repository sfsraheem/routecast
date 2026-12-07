/**
 * Risk levels and their presentation. Mirrors backend `RiskLevel` (docs/PLAN.md §3.1).
 * Colors are paired with text labels everywhere so risk is never conveyed by color alone.
 */
export const RISK_LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL'] as const

export type RiskLevel = (typeof RISK_LEVELS)[number]
export type RiskLevelOrUnknown = RiskLevel | 'UNKNOWN'

interface RiskStyle {
  label: string
  color: string
}

export const RISK_STYLES: Record<RiskLevelOrUnknown, RiskStyle> = {
  LOW: { label: 'Low', color: '#2e9e5b' },
  MODERATE: { label: 'Moderate', color: '#e0b100' },
  HIGH: { label: 'High', color: '#ef7d22' },
  SEVERE: { label: 'Severe', color: '#d7263d' },
  NO_TRAVEL: { label: 'No Travel', color: '#5b1a7a' },
  UNKNOWN: { label: 'Unknown', color: '#9aa0a6' },
}

/** Numeric score used by the heatmap (0 = Low … 4 = No Travel). */
export function riskScore(level: RiskLevel): number {
  return RISK_LEVELS.indexOf(level)
}

export function riskFromScore(score: number): RiskLevelOrUnknown {
  return RISK_LEVELS[score] ?? 'UNKNOWN'
}
