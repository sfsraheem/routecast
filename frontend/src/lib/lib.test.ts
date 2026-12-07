import { describe, expect, it } from 'vitest'

import { encodePolyline, route } from '../test/fixtures'
import {
  formatDateTime,
  formatDuration,
  formatMiles,
  formatShortTime,
  formatWind,
  nextFullHour,
  toLocalInputValue,
} from './format'
import {
  boundsOf,
  checkpointPoints,
  cumulativeMiles,
  haversineMi,
  pointAlong,
  riskSegments,
  routeLabels,
  sliceLine,
} from './geo'
import { decodePolyline, type LngLat } from './polyline'

describe('decodePolyline', () => {
  it('decodes the Google reference example into [lng, lat] pairs', () => {
    expect(decodePolyline('_p~iF~ps|U_ulLnnqC_mqNvxq`@')).toEqual([
      [-120.2, 38.5],
      [-120.95, 40.7],
      [-126.453, 43.252],
    ])
    expect(decodePolyline('')).toEqual([])
  })

  it('round-trips with the encoder', () => {
    const points: [number, number][] = [
      [30.12345, -95.54321],
      [-10.5, 170.25],
    ]
    expect(decodePolyline(encodePolyline(points))).toEqual(points.map(([lat, lng]) => [lng, lat]))
  })
})

describe('geometry', () => {
  const line: LngLat[] = [
    [-95, 30],
    [-95, 31],
    [-95, 32],
  ]
  const cum = cumulativeMiles(line)

  it('measures along the line', () => {
    expect(haversineMi([-95, 30], [-95, 31])).toBeCloseTo(69.09, 1)
    expect(cum[2]).toBeCloseTo(2 * 69.09, 0)
  })

  it('interpolates and clamps positions', () => {
    expect(pointAlong(line, cum, cum[1]! / 2)).toEqual([-95, 30.5])
    expect(pointAlong(line, cum, -1)).toEqual([-95, 30])
    expect(pointAlong(line, cum, 1e6)).toEqual([-95, 32])
    expect(pointAlong([[-95, 30]], [0], 5)).toEqual([-95, 30])
  })

  it('slices the part of a line between two distances', () => {
    const part = sliceLine(line, cum, cum[1]! / 2, cum[2]! * 0.75)
    expect(part[0]).toEqual([-95, 30.5])
    expect(part[1]).toEqual([-95, 31]) // interior vertex kept
    expect(part[2]![1]).toBeCloseTo(31.5)
  })

  it('splits routes into risk-coloured segments scaled onto the display geometry', () => {
    const r = route('A', 1, {
      distance_mi: 200, // road miles; the display line is ~138 mi
      checkpoints: [
        { ...route('A', 1).checkpoints[0]!, covers_from_mi: 0, covers_to_mi: 100, level: 'LOW' },
        {
          ...route('A', 1).checkpoints[1]!,
          covers_from_mi: 100,
          covers_to_mi: 200,
          level: 'SEVERE',
        },
        { ...route('A', 1).checkpoints[2]!, covers_from_mi: 200, covers_to_mi: 200, level: 'HIGH' },
      ],
    })
    const segments = riskSegments([{ route: r, coords: line, cum }])
    expect(segments.features.map((f) => f.properties.level)).toEqual(['LOW', 'SEVERE'])
    expect(segments.features[0]!.geometry.coordinates.at(-1)).toEqual([-95, 31]) // halfway
    expect(segments.features[1]!.geometry.coordinates.at(-1)).toEqual([-95, 32])
  })

  it('builds checkpoint points, route labels and bounds', () => {
    const r = route('A', 1)
    expect(checkpointPoints(r).features).toHaveLength(3)
    expect(checkpointPoints(r).features[1]!.properties).toEqual({
      routeId: 'A',
      index: 1,
      level: 'LOW',
    })
    expect(
      routeLabels([{ route: r, coords: line, cum }]).features[0]!.geometry.coordinates,
    ).toEqual([-95, 31])
    expect(boundsOf([line, [[-96, 29]]])).toEqual([
      [-96, 29],
      [-95, 32],
    ])
    expect(boundsOf([])).toBeNull()
  })
})

describe('format', () => {
  it('formats durations and distances', () => {
    expect(formatDuration(0)).toBe('0 min')
    expect(formatDuration(1440)).toBe('24 min')
    expect(formatDuration(3600)).toBe('1 h')
    expect(formatDuration(49_680)).toBe('13 h 48 min')
    expect(formatMiles(0)).toBe('0 mi')
    expect(formatMiles(4.24)).toBe('4.2 mi')
    expect(formatMiles(1003.6)).toBe('1,004 mi')
  })

  it('formats times in the viewer time zone', () => {
    expect(formatDateTime('2026-12-08T14:20:00Z')).toBe('Tue, Dec 8, 2:20 PM UTC')
    expect(formatShortTime('2026-12-08T14:20:00Z')).toBe('Tue 2:20 PM')
  })

  it('formats weather values', () => {
    expect(formatWind(31.6, 44.2)).toBe('32 mph (gusts 44)')
    expect(formatWind(10, null)).toBe('10 mph')
  })

  it('produces datetime-local values and a next-hour default', () => {
    const now = new Date('2026-12-08T14:20:30Z')
    expect(toLocalInputValue(now)).toBe('2026-12-08T14:20')
    expect(nextFullHour(now).toISOString()).toBe('2026-12-08T15:00:00.000Z')
  })
})
