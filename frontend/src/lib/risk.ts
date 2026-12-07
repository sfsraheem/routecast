import type { RiskLevelName } from '../api/types'

/**
 * Risk levels and their presentation. Mirrors backend `RiskLevel` (docs/PLAN.md §3.1).
 * Colour is always paired with a text label so risk is never conveyed by colour alone.
 */
export const RISK_LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL'] as const

export type RiskLevel = (typeof RISK_LEVELS)[number]
export type RiskLevelOrUnknown = RiskLevelName

interface RiskStyle {
  label: string
  color: string
  /** Text colour with WCAG AA contrast on ``color``. */
  text: string
}

export const RISK_STYLES: Record<RiskLevelOrUnknown, RiskStyle> = {
  LOW: { label: 'Low', color: '#1e7f46', text: '#ffffff' },
  MODERATE: { label: 'Moderate', color: '#e0b100', text: '#1f2937' },
  HIGH: { label: 'High', color: '#ef7d22', text: '#1f2937' },
  SEVERE: { label: 'Severe', color: '#d7263d', text: '#ffffff' },
  NO_TRAVEL: { label: 'No Travel', color: '#5b1a7a', text: '#ffffff' },
  UNKNOWN: { label: 'Unknown', color: '#9aa0a6', text: '#1f2937' },
}

/** Numeric score used by the heatmap (0 = Low … 4 = No Travel). */
export function riskScore(level: RiskLevel): number {
  return RISK_LEVELS.indexOf(level)
}

export function riskFromScore(score: number): RiskLevelOrUnknown {
  return RISK_LEVELS[score] ?? 'UNKNOWN'
}

/** MapLibre expression colouring a feature by its ``level`` property. */
export const RISK_COLOR_EXPRESSION = [
  'match',
  ['get', 'level'],
  ...RISK_LEVELS.flatMap((level) => [level, RISK_STYLES[level].color]),
  RISK_STYLES.UNKNOWN.color,
] as unknown as string
