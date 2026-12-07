export interface Arrival {
  routeId: string
  /** Hours after the slider's start; may exceed the slider range. */
  hour: number
  recommended: boolean
}

export interface ArrivalGroup {
  hour: number
  routeIds: string[]
  includesRecommended: boolean
}

/**
 * Merge arrivals closer than ``minGapFraction`` of the track into one flag
 * ("B·C"), so flags never overlap. Ordered by arrival time.
 */
export function groupArrivals(
  arrivals: Arrival[],
  maxHour: number,
  minGapFraction = 0.08,
): ArrivalGroup[] {
  const groups: ArrivalGroup[] = []
  for (const a of [...arrivals].sort((x, y) => x.hour - y.hour)) {
    if (a.hour > maxHour) continue
    const last = groups.at(-1)
    if (last && a.hour - last.hour < maxHour * minGapFraction) {
      last.routeIds.push(a.routeId)
      last.includesRecommended ||= a.recommended
    } else {
      groups.push({ hour: a.hour, routeIds: [a.routeId], includesRecommended: a.recommended })
    }
  }
  return groups
}
