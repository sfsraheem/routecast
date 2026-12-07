import { act, render, renderHook, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Heatmap } from '../../api/types'
import { cumulativeMiles, truckPoints, truckPosition } from '../../lib/geo'
import {
  heatmapColor,
  heatmapFeatures,
  heatmapOpacity,
  heatmapRadius,
  hourSummary,
  UNKNOWN_SCORE,
} from '../../lib/heatmap'
import type { LngLat } from '../../lib/polyline'
import { RISK_STYLES } from '../../lib/risk'
import { useTimeline, useTimelineStore } from '../../store/timeline'
import { route } from '../../test/fixtures'
import { groupArrivals } from './arrivals'
import { TimeSlider } from './TimeSlider'

const TRIP_ID = '3f1c1a52-8d1e-4c34-9f5b-2b7f0c2d9e11'

const HEATMAP: Heatmap = {
  trip_id: TRIP_ID,
  start_at: '2026-12-08T14:00:00Z',
  hours: 4,
  spacing_deg: 0.25,
  points: {
    lat: [41.0, 41.25],
    lng: [-88.0, -88.25],
    levels: ['0123', '4--0'],
  },
}

beforeEach(() => {
  useTimelineStore.setState({ tripId: null, hour: 0, playing: false, showHeatmap: true })
})

describe('heatmap layer data', () => {
  it('turns the columnar payload into points carrying every hour', () => {
    const fc = heatmapFeatures(HEATMAP)
    expect(fc.features).toHaveLength(2)
    expect(fc.features[0]!.geometry.coordinates).toEqual([-88.0, 41.0])
    expect(fc.features[0]!.properties).toEqual({ h0: 0, h1: 1, h2: 2, h3: 3 })
    expect(fc.features[1]!.properties).toEqual({
      h0: 4,
      h1: UNKNOWN_SCORE,
      h2: UNKNOWN_SCORE,
      h3: 0,
    })
  })

  it('paint expressions read the slider hour and use the legend colours', () => {
    const color = heatmapColor(7) as unknown[]
    expect(color[1]).toEqual(['get', 'h7'])
    expect(color).toContain(RISK_STYLES.SEVERE.color)
    expect(color.at(-1)).toBe('rgba(0,0,0,0)') // unknown hours are not drawn
    const opacity = heatmapOpacity(7) as unknown[]
    expect(opacity[1]).toEqual(['get', 'h7'])
    expect(opacity.at(-1)).toBe(0)
  })

  it('radius doubles per zoom level so neighbouring points keep overlapping', () => {
    const [, , , z0, r0, z16, r16] = heatmapRadius(0.25) as [
      unknown,
      unknown,
      unknown,
      number,
      number,
      number,
      number,
    ]
    expect(z0).toBe(0)
    expect(z16).toBe(16)
    expect(r16 / r0).toBe(2 ** 16)
    expect(r0).toBeGreaterThan((0.25 / 360) * 512 * 0.5) // at least half the spacing
  })

  it('summarises risk areas per hour', () => {
    expect(hourSummary(HEATMAP, 0)).toEqual({ 0: 1, 4: 1 })
    expect(hourSummary(HEATMAP, 1)).toEqual({ 1: 1, [UNKNOWN_SCORE]: 1 })
    expect(hourSummary(HEATMAP, 99)).toEqual({ [UNKNOWN_SCORE]: 2 })
  })
})

describe('truck positions', () => {
  const coords: LngLat[] = [
    [-95, 30],
    [-95, 31],
    [-95, 32],
  ]
  const elapsed = [0, 3600, 3600 * 3] // second leg is slower

  it('follows the per-vertex travel times', () => {
    expect(truckPosition(coords, elapsed, 1800)).toEqual({
      position: [-95, 30.5],
      status: 'en-route',
    })
    expect(truckPosition(coords, elapsed, 3600 * 2).position).toEqual([-95, 31.5])
  })

  it('waits at the origin before departure and parks at the destination', () => {
    expect(truckPosition(coords, elapsed, -600)).toEqual({ position: [-95, 30], status: 'waiting' })
    expect(truckPosition(coords, elapsed, 0).status).toBe('en-route')
    expect(truckPosition(coords, elapsed, 99_999)).toEqual({
      position: [-95, 32],
      status: 'arrived',
    })
    expect(truckPosition(coords, [0, 0, 0], 10).status).toBe('arrived')
    expect(() => truckPosition([], [], 0)).toThrow('no geometry')
  })

  it('builds one truck feature per route', () => {
    const r = route('A', 1, { elapsed_s: elapsed })
    const fc = truckPoints([{ route: r, coords, cum: cumulativeMiles(coords) }], 1800)
    expect(fc.features[0]!.properties).toEqual({ routeId: 'A', status: 'en-route' })
  })
})

describe('arrival flags', () => {
  it('groups arrivals that would overlap and drops those off the track', () => {
    const groups = groupArrivals(
      [
        { routeId: 'C', hour: 9.2, recommended: false },
        { routeId: 'A', hour: 7.5, recommended: false },
        { routeId: 'B', hour: 8.1, recommended: true },
        { routeId: 'D', hour: 30, recommended: false },
        { routeId: 'E', hour: 60, recommended: false },
      ],
      48,
    )
    expect(groups).toEqual([
      { hour: 7.5, routeIds: ['A', 'B', 'C'], includesRecommended: true },
      { hour: 30, routeIds: ['D'], includesRecommended: false },
    ])
  })
})

describe('timeline store', () => {
  it('scopes the hour to its trip and stops playback at the end', () => {
    const { result, rerender } = renderHook(({ id }) => useTimeline(id), {
      initialProps: { id: TRIP_ID as string | null },
    })
    act(() => result.current!.setHour(3))
    act(() => result.current!.setPlaying(true))
    expect(result.current).toMatchObject({ hour: 3, playing: true })

    act(() => result.current!.advance(4))
    expect(result.current).toMatchObject({ hour: 4, playing: false }) // reached the end

    rerender({ id: 'another-trip' })
    expect(result.current).toMatchObject({ hour: 0, playing: false })
    act(() => result.current!.setPlaying(true)) // starting another trip resets its hour
    expect(useTimelineStore.getState()).toMatchObject({ tripId: 'another-trip', hour: 0 })

    act(() => result.current!.setShowHeatmap(false))
    expect(result.current!.showHeatmap).toBe(false)
    rerender({ id: null })
    expect(result.current).toBeNull()
  })
})

function Slider(props: {
  status?: 'loading' | 'error' | 'ready'
  summary?: Record<number, number>
}) {
  const timeline = useTimeline(TRIP_ID)!
  return (
    <TimeSlider
      tripId={TRIP_ID}
      startIso="2026-12-08T14:00:00Z"
      hours={49}
      timeline={timeline}
      arrivals={[{ routeId: 'A', hour: 13.4, recommended: true }]}
      status={props.status ?? 'ready'}
      summary={props.summary ?? { 0: 10, 2: 3, 3: 1 }}
    />
  )
}

describe('TimeSlider', () => {
  it('shows the hour, its clock time and the hazards at that hour', () => {
    render(<Slider />)
    expect(screen.getByText('Forecast T+0 h')).toBeInTheDocument()
    expect(screen.getByText('Tue, Dec 8, 2:00 PM UTC')).toBeInTheDocument()
    expect(screen.getByText('3 High')).toBeInTheDocument()
    expect(screen.getByText('1 Severe')).toBeInTheDocument()
    expect(screen.getByTitle('Arrival: Route A')).toBeInTheDocument()
  })

  it('scrubbing moves the hour and stops playback', () => {
    useTimelineStore.setState({ tripId: TRIP_ID, playing: true })
    render(<Slider />)
    const slider = screen.getByRole('slider', { name: 'Hours after departure' })
    act(() => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
      setter.call(slider, '12')
      slider.dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(useTimelineStore.getState()).toMatchObject({ hour: 12, playing: false })
    expect(screen.getByText('Forecast T+12 h')).toBeInTheDocument()
    expect(slider).toHaveAttribute('aria-valuetext', 'T plus 12 hours, Wed, Dec 9, 2:00 AM UTC')
  })

  it('plays hour by hour and restarts from the beginning at the end', async () => {
    vi.useFakeTimers()
    try {
      render(<Slider />)
      act(() => screen.getByRole('button', { name: 'Play forecast' }).click())
      await act(async () => vi.advanceTimersByTime(650 * 3))
      expect(useTimelineStore.getState().hour).toBe(3)
      act(() => screen.getByRole('button', { name: 'Pause forecast playback' }).click())
      await act(async () => vi.advanceTimersByTime(650 * 3))
      expect(useTimelineStore.getState().hour).toBe(3)

      act(() => useTimelineStore.setState({ hour: 48 }))
      act(() => screen.getByRole('button', { name: 'Play forecast' }).click())
      expect(useTimelineStore.getState()).toMatchObject({ hour: 0, playing: true })
    } finally {
      vi.useRealTimers()
    }
  })

  it('toggles the heatmap layer', async () => {
    const user = userEvent.setup()
    render(<Slider />)
    await user.click(screen.getByRole('checkbox', { name: 'Heatmap' }))
    expect(useTimelineStore.getState().showHeatmap).toBe(false)
  })

  it.each([
    ['loading', {}, 'Loading the corridor forecast…'],
    ['error', {}, 'Heatmap unavailable right now; routes are unaffected.'],
    ['ready', { 0: 40 }, 'No hazardous weather in the corridor at this hour'],
  ] as const)('status %s', (status, summary, text) => {
    render(<Slider status={status} summary={summary} />)
    expect(screen.getByText(text)).toBeInTheDocument()
    const play = screen.getByRole('button', { name: 'Play forecast' })
    if (status === 'ready') expect(play).toBeEnabled()
    else expect(play).toBeDisabled()
  })
})
