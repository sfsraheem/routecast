import type { Place, Problem, Trip, TripCreate, Heatmap } from './types'

const BASE = '/api'

/** An error response from the API (RFC 7807 problem details) or the network. */
export class ApiError extends Error {
  readonly status: number
  readonly problem: Problem | null
  /** Field path ("origin.lat") -> messages, from 400 validation problems. */
  readonly fieldErrors: Record<string, string[]>

  constructor(status: number, problem: Problem | null, fallback: string) {
    super(problem?.detail ?? problem?.title ?? fallback)
    this.name = 'ApiError'
    this.status = status
    this.problem = problem
    this.fieldErrors = flattenErrors(problem?.errors)
  }

  /** Worth retrying later (provider outage, rate limit, network). */
  get isTransient(): boolean {
    return this.status === 0 || this.status === 429 || this.status === 503
  }
}

export function flattenErrors(errors: unknown, prefix = ''): Record<string, string[]> {
  if (errors === null || errors === undefined) return {}
  if (typeof errors === 'string') return { [prefix || 'non_field_errors']: [errors] }
  if (Array.isArray(errors)) {
    if (errors.every((e) => typeof e === 'string'))
      return { [prefix || 'non_field_errors']: errors }
    return Object.assign({}, ...errors.map((e, i) => flattenErrors(e, `${prefix}[${i}]`)))
  }
  if (typeof errors === 'object') {
    return Object.assign(
      {},
      ...Object.entries(errors).map(([key, value]) =>
        flattenErrors(value, prefix ? `${prefix}.${key}` : key),
      ),
    )
  }
  return {}
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...init.headers },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, null, 'Cannot reach the Routecast server. Check your connection.')
  }
  if (!response.ok) {
    let problem: Problem | null = null
    try {
      problem = (await response.json()) as Problem
    } catch {
      // Non-JSON error page (e.g. a proxy); fall back to the status text.
    }
    throw new ApiError(response.status, problem, `Request failed (${response.status})`)
  }
  return (await response.json()) as T
}

export const api = {
  searchPlaces: async (query: string, signal?: AbortSignal): Promise<Place[]> => {
    const params = new URLSearchParams({ q: query, limit: '6' })
    const body = await request<{ results: Place[] }>(`/geocode/?${params}`, { signal })
    return body.results
  },
  planTrip: (body: TripCreate): Promise<Trip> =>
    request<Trip>('/trips/', { method: 'POST', body: JSON.stringify(body) }),
  getTrip: (id: string, signal?: AbortSignal): Promise<Trip> =>
    request<Trip>(`/trips/${id}/`, { signal }),
  getHeatmap: (id: string, signal?: AbortSignal): Promise<Heatmap> =>
    request<Heatmap>(`/trips/${id}/heatmap/`, { signal }),
}
