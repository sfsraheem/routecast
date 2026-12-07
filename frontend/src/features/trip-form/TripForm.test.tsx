import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { CHICAGO, DENVER } from '../../test/fixtures'
import { TripForm } from './TripForm'
import {
  defaultFormValues,
  serverFieldErrors,
  type TripFormValues,
  validateTripForm,
} from './validation'

const NOW = new Date('2026-12-08T14:20:00Z')

function values(overrides: Partial<TripFormValues> = {}): TripFormValues {
  return {
    origin: CHICAGO,
    destination: DENVER,
    departure: '2026-12-08T16:00',
    loadWeight: '42000',
    interval: 'auto',
    ...overrides,
  }
}

describe('validateTripForm', () => {
  it('builds the API body', () => {
    const { errors, body } = validateTripForm(values({ interval: '25' }), NOW)
    expect(errors).toEqual({})
    expect(body).toEqual({
      origin: CHICAGO,
      destination: DENVER,
      departure_at: '2026-12-08T16:00:00.000Z',
      load_weight_lb: 42000,
      sample_interval_mi: 25,
    })
    expect(validateTripForm(values(), NOW).body?.sample_interval_mi).toBeNull()
  })

  it.each([
    [{ origin: null }, 'origin'],
    [{ destination: null }, 'destination'],
    [{ destination: CHICAGO }, 'destination'],
    [{ departure: '' }, 'departure_at'],
    [{ departure: '2026-12-08T13:00' }, 'departure_at'], // > 1 h ago
    [{ departure: '2026-12-16T00:00' }, 'departure_at'], // > 7 days ahead
    [{ loadWeight: '' }, 'load_weight_lb'],
    [{ loadWeight: '0' }, 'load_weight_lb'],
    [{ loadWeight: '80001' }, 'load_weight_lb'],
    [{ loadWeight: '1000.5' }, 'load_weight_lb'],
  ] as const)('rejects %o', (overrides, field) => {
    const { errors, body } = validateTripForm(values(overrides), NOW)
    expect(errors).toHaveProperty(field)
    expect(body).toBeNull()
  })

  it('maps server field errors onto form fields', () => {
    expect(
      serverFieldErrors({ 'origin.lat': ['Bad'], departure_at: ['Too far'], other: ['x'] }),
    ).toEqual({ origin: 'Bad', departure_at: 'Too far' })
  })

  it('defaults to the next full hour and a typical load', () => {
    expect(defaultFormValues(NOW)).toMatchObject({
      departure: '2026-12-08T15:00',
      loadWeight: '35000',
    })
  })
})

function renderForm(initial: TripFormValues, onSubmit = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <TripForm initialValues={initial} pending={false} serverErrors={{}} onSubmit={onSubmit} />
    </QueryClientProvider>,
  )
  return onSubmit
}

describe('TripForm', () => {
  it('picks places with the keyboard and submits the trip', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      const results = url.includes('q=Chi') ? [CHICAGO] : [DENVER]
      return new Response(JSON.stringify({ results }), { status: 200 })
    })
    const user = userEvent.setup()
    const departure = values().departure
    const onSubmit = renderForm(values({ origin: null, destination: null, departure }))

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Chi')
    expect(await screen.findByRole('option', { name: 'Chicago, IL' })).toBeInTheDocument()
    await user.keyboard('{Enter}')
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue('Chicago, IL')

    await user.type(screen.getByRole('combobox', { name: 'To' }), 'Den')
    await user.click(await screen.findByRole('option', { name: 'Denver, CO' }))
    await user.click(screen.getByRole('radio', { name: '10 mi' }))
    await user.click(screen.getByRole('button', { name: 'Find safest route' }))

    expect(onSubmit).toHaveBeenCalledTimes(1)
    expect(onSubmit.mock.calls[0]![0]).toMatchObject({
      origin: CHICAGO,
      destination: DENVER,
      load_weight_lb: 42000,
      sample_interval_mi: 10,
    })
  })

  it('shows field errors and does not submit an incomplete trip', async () => {
    const user = userEvent.setup()
    const onSubmit = renderForm(values({ origin: null, loadWeight: '0' }))
    await user.click(screen.getByRole('button', { name: 'Find safest route' }))
    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByText('Choose a starting point from the list')).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText(/whole number of pounds/)).toBeInTheDocument()
  })

  it('swaps origin and destination', async () => {
    const user = userEvent.setup()
    renderForm(values())
    await user.click(screen.getByRole('button', { name: 'Swap origin and destination' }))
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue('Denver, CO')
    expect(screen.getByRole('combobox', { name: 'To' })).toHaveValue('Chicago, IL')
  })

  it('typing after choosing a place clears the choice but keeps the text', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(
        async () => new Response(JSON.stringify({ results: [] }), { status: 200 }),
      )
    const user = userEvent.setup()
    const onSubmit = renderForm(values())
    const from = screen.getByRole('combobox', { name: 'From' })
    await user.type(from, 'x')
    expect(from).toHaveValue('Chicago, ILx')
    await waitFor(() => expect(screen.getByText('No matching places')).toBeInTheDocument())
    // Focusing a field that already holds a chosen place never searched for its label.
    expect(fetchSpy.mock.calls.map(([url]) => String(url))).toEqual([
      '/api/geocode/?q=Chicago%2C+ILx&limit=6',
    ])
    await user.click(screen.getByRole('button', { name: 'Find safest route' }))
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
