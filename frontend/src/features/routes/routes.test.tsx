import { act, render, renderHook, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { ApiError } from '../../api/client'
import { useSelectionStore, useTripSelection } from '../../store/selection'
import { checkpoint, route, trip } from '../../test/fixtures'
import { CheckpointDetails } from './CheckpointDetails'
import { ErrorPanel, Warnings } from './StatusPanels'
import { TripResults } from './TripResults'

beforeEach(() => {
  useSelectionStore.setState({ tripId: null, routeId: null, checkpointIndex: null, focusToken: 0 })
})

function Results({ value = trip() }) {
  const selection = useTripSelection(value)!
  return <TripResults trip={value} selection={selection} />
}

describe('TripResults', () => {
  it('lists routes best first with the recommendation and its reason', () => {
    render(<Results />)
    const cards = screen
      .getAllByRole('button', { pressed: undefined })
      .filter((b) => b.hasAttribute('aria-pressed'))
    expect(cards.map((c) => within(c).getByRole('heading').textContent)).toEqual([
      'Route B · via I-80 · I-76',
      'Route A · via I-80 · I-76',
      'Route C · via I-80 · I-76',
    ])
    expect(within(cards[0]!).getByText('Recommended')).toBeInTheDocument()
    expect(within(cards[0]!).getByText('Reason for B')).toBeInTheDocument()
    expect(cards[0]).toHaveAttribute('aria-pressed', 'true') // recommended selected by default
    expect(screen.getByText('Checkpoints · Route B')).toBeInTheDocument()
  })

  it('selecting a card shows that route’s checkpoints', async () => {
    const user = userEvent.setup()
    render(<Results />)
    await user.click(screen.getByRole('button', { name: /Route C/ }))
    expect(screen.getByRole('button', { name: /Route C/ })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('Checkpoints · Route C')).toBeInTheDocument()
  })

  it('selecting a table row selects the checkpoint and asks the map to focus it', async () => {
    const user = userEvent.setup()
    render(<Results />)
    const rows = screen.getAllByRole('row').slice(1)
    await user.click(rows[1]!)
    const state = useSelectionStore.getState()
    expect(state).toMatchObject({ routeId: 'B', checkpointIndex: 1, focusToken: 1 })
    expect(rows[1]).toHaveAttribute('aria-selected', 'true')
  })

  it('highlights risky metrics and shows warnings', () => {
    const risky = route('B', 1, {
      metrics: {
        no_travel_mi: 12,
        severe_mi: 40,
        high_mi: 5,
        unknown_mi: 0,
        avg_risk: 1.5,
        max_level: 'NO_TRAVEL',
      },
    })
    render(
      <Results
        value={trip({ routes: [risky], warnings: ['Every route crosses No-Travel conditions.'] })}
      />,
    )
    expect(screen.getByText('12 mi')).toHaveClass('text-red-700')
    expect(screen.getByText('40 mi')).toHaveClass('text-red-700')
    expect(screen.getByText('No Travel')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Warnings' })).toHaveTextContent('No-Travel')
  })
})

describe('selection store', () => {
  it('falls back to the recommended route for a different trip', () => {
    const first = trip()
    const second = trip({ id: '00000000-0000-0000-0000-000000000002', recommended_route_id: 'C' })
    const { result, rerender } = renderHook(({ t }) => useTripSelection(t), {
      initialProps: { t: first },
    })
    act(() => result.current!.selectCheckpoint('A', 2))
    expect(result.current).toMatchObject({ routeId: 'A', checkpointIndex: 2 })
    rerender({ t: second })
    expect(result.current).toMatchObject({ routeId: 'C', checkpointIndex: null })
    act(() => result.current!.selectRoute('A'))
    act(() => result.current!.clearCheckpoint())
    expect(result.current).toMatchObject({ routeId: 'A', checkpointIndex: null })
    expect(renderHook(() => useTripSelection(null)).result.current).toBeNull()
  })
})

describe('CheckpointDetails', () => {
  it('explains the rating, including load rules', () => {
    const cp = checkpoint(3, 150, [125, 175], 'NO_TRAVEL', {
      weather: { wind_mph: 47.4, gust_mph: 61, rain_in_hr: 0.12, snow_in_hr: 0 },
      factors: { wind: 'NO_TRAVEL', rain: 'MODERATE', snow: 'LOW' },
      drivers: ['wind'],
      load_rule: {
        id: 'wind_45_54_over_30k',
        description: 'Wind 45-54 mph with load over 30,000 lb: No Travel',
      },
    })
    render(<CheckpointDetails checkpoint={cp} routeLabel="Route A" />)
    expect(screen.getByText('Route A · mile 150')).toBeInTheDocument()
    expect(screen.getByText('47 mph (gusts 61)')).toBeInTheDocument()
    expect(screen.getByText('0.12 in/hr')).toBeInTheDocument()
    expect(screen.getByText('Driven by wind.')).toBeInTheDocument()
    expect(screen.getByText(/Load rule: Wind 45-54 mph/)).toBeInTheDocument()
    expect(screen.getByText('Covers miles 125–175 of the route')).toBeInTheDocument()
  })

  it('says when no forecast exists', () => {
    render(
      <CheckpointDetails checkpoint={checkpoint(0, 0, [0, 5], 'UNKNOWN')} routeLabel="Route A" />,
    )
    expect(screen.getByText(/No forecast is available/)).toBeInTheDocument()
  })
})

describe('status panels', () => {
  it('explains API errors and offers a retry for transient ones', async () => {
    const user = userEvent.setup()
    let retried = false
    const unavailable = new ApiError(
      503,
      { type: 'x', title: 'Down', status: 503, detail: 'Weather service unavailable.' },
      '',
    )
    render(<ErrorPanel error={unavailable} onRetry={() => (retried = true)} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Weather service unavailable.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(retried).toBe(true)
  })

  it.each([
    [
      new ApiError(422, { type: 'no-route', title: 'No route found', status: 422 }, ''),
      'No truck route found',
    ],
    [new ApiError(404, null, 'nf'), 'Trip not found'],
    [
      new ApiError(400, { type: 'v', title: 'Invalid request', status: 400 }, ''),
      'check the highlighted fields',
    ],
    [new Error('boom'), 'boom'],
    ['weird', 'Unexpected error.'],
  ])('describes %s', (error, text) => {
    render(<ErrorPanel error={error} />)
    expect(screen.getByRole('alert')).toHaveTextContent(text)
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('renders nothing without warnings', () => {
    const { container } = render(<Warnings warnings={[]} />)
    expect(container).toBeEmptyDOMElement()
  })
})
