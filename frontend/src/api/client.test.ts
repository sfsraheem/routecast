import { describe, expect, it, vi } from 'vitest'

import { api, ApiError, flattenErrors } from './client'

function mockFetch(status: number, body: unknown) {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(typeof body === 'string' ? body : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  )
}

describe('api client', () => {
  it('posts trips as JSON to the API', async () => {
    const fetchSpy = mockFetch(201, { id: 'x' })
    const body = {
      origin: { label: 'A', lat: 1, lng: 2 },
      destination: { label: 'B', lat: 3, lng: 4 },
      departure_at: '2026-12-08T14:00:00.000Z',
      load_weight_lb: 1000,
      sample_interval_mi: null,
    }
    await expect(api.planTrip(body)).resolves.toEqual({ id: 'x' })
    const [url, init] = fetchSpy.mock.calls[0]!
    expect(url).toBe('/api/trips/')
    expect(init?.method).toBe('POST')
    expect(JSON.parse(init?.body as string)).toEqual(body)
  })

  it('encodes search queries', async () => {
    const fetchSpy = mockFetch(200, { results: [] })
    await api.searchPlaces('St. Louis, MO')
    expect(fetchSpy.mock.calls[0]![0]).toBe('/api/geocode/?q=St.+Louis%2C+MO&limit=6')
  })

  it('turns problem+json responses into ApiError with field errors', async () => {
    mockFetch(400, {
      type: 'validation-error',
      title: 'Invalid request',
      status: 400,
      errors: { origin: { lat: ['Too high'] }, load_weight_lb: ['Too heavy'] },
    })
    const error = await api.getTrip('id').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(400)
    expect((error as ApiError).message).toBe('Invalid request')
    expect((error as ApiError).fieldErrors).toEqual({
      'origin.lat': ['Too high'],
      load_weight_lb: ['Too heavy'],
    })
  })

  it('prefers the problem detail and flags transient failures', async () => {
    mockFetch(503, {
      type: 'provider-unavailable',
      title: 'Down',
      status: 503,
      detail: 'Try later',
    })
    const error = (await api.getHeatmap('id').catch((e: unknown) => e)) as ApiError
    expect(error.message).toBe('Try later')
    expect(error.isTransient).toBe(true)
  })

  it('handles non-JSON errors and network failures', async () => {
    mockFetch(502, '<html>bad gateway</html>')
    const badGateway = (await api.getTrip('id').catch((e: unknown) => e)) as ApiError
    expect(badGateway.message).toBe('Request failed (502)')
    expect(badGateway.isTransient).toBe(false)

    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))
    const offline = (await api.getTrip('id').catch((e: unknown) => e)) as ApiError
    expect(offline.status).toBe(0)
    expect(offline.isTransient).toBe(true)
  })

  it('lets aborts propagate untouched', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new DOMException('aborted', 'AbortError'))
    await expect(api.searchPlaces('chi')).rejects.toHaveProperty('name', 'AbortError')
  })
})

describe('flattenErrors', () => {
  it('flattens nested DRF error shapes', () => {
    expect(flattenErrors(undefined)).toEqual({})
    expect(flattenErrors('bad')).toEqual({ non_field_errors: ['bad'] })
    expect(flattenErrors({ a: [{ b: ['x'] }] })).toEqual({ 'a[0].b': ['x'] })
    expect(flattenErrors(42)).toEqual({})
  })
})
