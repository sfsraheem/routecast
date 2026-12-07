import type { FeatureCollection, Point } from 'geojson'
import type { ExpressionSpecification } from 'maplibre-gl'

import type { Heatmap } from '../api/types'
import { RISK_LEVELS, RISK_STYLES } from './risk'

/** Score stored for hours with no forecast ('-' in the API payload). */
export const UNKNOWN_SCORE = -1

export type HeatmapProps = Record<string, number>

export const hourKey = (hour: number) => `h${hour}`

/**
 * Columnar API payload -> GeoJSON points, each carrying all 49 hourly scores as
 * properties h0..h48. Built once per trip: the slider then only swaps which
 * property the paint expressions read, so no data is ever re-uploaded.
 */
export function heatmapFeatures(heatmap: Heatmap): FeatureCollection<Point, HeatmapProps> {
  const { lat, lng, levels } = heatmap.points
  return {
    type: 'FeatureCollection',
    features: lat.map((latitude, i) => {
      const properties: HeatmapProps = {}
      const hourly = levels[i] ?? ''
      for (let h = 0; h < hourly.length; h++) {
        const c = hourly[h]!
        properties[hourKey(h)] = c === '-' ? UNKNOWN_SCORE : Number(c)
      }
      return {
        type: 'Feature',
        properties,
        geometry: { type: 'Point', coordinates: [lng[i]!, latitude] },
      }
    }),
  }
}

/** Colour by risk class at ``hour`` — exactly the legend's colours. */
export function heatmapColor(hour: number): ExpressionSpecification {
  return [
    'match',
    ['get', hourKey(hour)],
    ...RISK_LEVELS.flatMap((level, score) => [score, RISK_STYLES[level].color]),
    'rgba(0,0,0,0)',
  ] as unknown as ExpressionSpecification
}

/** Calm areas stay faint so hazards stand out; unknown cells are not drawn. */
export function heatmapOpacity(hour: number): ExpressionSpecification {
  return ['match', ['get', hourKey(hour)], 0, 0.05, 1, 0.4, 2, 0.48, 3, 0.56, 4, 0.64, 0]
}

/**
 * Circle radius that keeps neighbouring grid points overlapping at every zoom.
 * MapLibre maps 360° of longitude onto 512 px at zoom 0, doubling per zoom level;
 * exponential base-2 interpolation reproduces that scaling exactly.
 */
export function heatmapRadius(spacingDeg: number): ExpressionSpecification {
  const atZoom0 = (spacingDeg / 360) * 512 * 1.25
  return ['interpolate', ['exponential', 2], ['zoom'], 0, atZoom0, 16, atZoom0 * 2 ** 16]
}

/** Count of points per risk score at ``hour`` (for the slider's summary). */
export function hourSummary(heatmap: Heatmap, hour: number): Record<number, number> {
  const counts: Record<number, number> = {}
  for (const levels of heatmap.points.levels) {
    const c = levels[hour]
    const score = c === undefined || c === '-' ? UNKNOWN_SCORE : Number(c)
    counts[score] = (counts[score] ?? 0) + 1
  }
  return counts
}
