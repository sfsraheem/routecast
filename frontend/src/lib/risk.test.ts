import { describe, expect, it } from 'vitest'

import { RISK_LEVELS, RISK_STYLES, riskFromScore, riskScore } from './risk'

describe('risk scale', () => {
  it('orders levels by score, matching the backend', () => {
    expect(RISK_LEVELS.map(riskScore)).toEqual([0, 1, 2, 3, 4])
  })

  it('round-trips scores and maps anything else to UNKNOWN', () => {
    expect(RISK_LEVELS.map((l) => riskFromScore(riskScore(l)))).toEqual([...RISK_LEVELS])
    expect(riskFromScore(-1)).toBe('UNKNOWN')
    expect(riskFromScore(9)).toBe('UNKNOWN')
  })

  it('has a label and color for every level', () => {
    for (const style of Object.values(RISK_STYLES)) {
      expect(style.label).not.toBe('')
      expect(style.color).toMatch(/^#[0-9a-f]{6}$/)
    }
  })
})
