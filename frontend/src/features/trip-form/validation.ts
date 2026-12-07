import type { Place, SampleInterval, TripCreate } from '../../api/types'
import { nextFullHour, toLocalInputValue } from '../../lib/format'

export const MAX_LOAD_LB = 80_000
const HOUR_MS = 3_600_000
const MAX_AHEAD_MS = 7 * 24 * HOUR_MS

export type IntervalChoice = 'auto' | `${SampleInterval}`

export interface TripFormValues {
  origin: Place | null
  destination: Place | null
  /** <input type="datetime-local"> value, interpreted in the viewer's time zone. */
  departure: string
  loadWeight: string
  interval: IntervalChoice
}

export type TripFormErrors = Partial<
  Record<'origin' | 'destination' | 'departure_at' | 'load_weight_lb', string>
>

/** Client-side checks mirroring the API's rules, for instant feedback. */
export function validateTripForm(
  values: TripFormValues,
  now: Date = new Date(),
): { errors: TripFormErrors; body: TripCreate | null } {
  const errors: TripFormErrors = {}
  if (!values.origin) errors.origin = 'Choose a starting point from the list'
  if (!values.destination) errors.destination = 'Choose a destination from the list'
  if (
    values.origin &&
    values.destination &&
    values.origin.lat === values.destination.lat &&
    values.origin.lng === values.destination.lng
  ) {
    errors.destination = 'Destination must differ from the starting point'
  }

  const departure = new Date(values.departure)
  if (!values.departure || Number.isNaN(departure.getTime())) {
    errors.departure_at = 'Enter a departure date and time'
  } else if (departure.getTime() < now.getTime() - HOUR_MS) {
    errors.departure_at = 'Departure cannot be more than 1 hour ago'
  } else if (departure.getTime() > now.getTime() + MAX_AHEAD_MS) {
    errors.departure_at = 'Forecasts reach 7 days ahead — pick an earlier departure'
  }

  const load = Number(values.loadWeight)
  if (!values.loadWeight.trim() || !Number.isInteger(load) || load < 1 || load > MAX_LOAD_LB) {
    errors.load_weight_lb = `Enter a whole number of pounds between 1 and ${MAX_LOAD_LB.toLocaleString('en-US')}`
  }

  if (Object.keys(errors).length > 0) return { errors, body: null }
  return {
    errors,
    body: {
      origin: values.origin!,
      destination: values.destination!,
      departure_at: departure.toISOString(),
      load_weight_lb: load,
      sample_interval_mi:
        values.interval === 'auto' ? null : (Number(values.interval) as SampleInterval),
    },
  }
}

/** Map API field errors ("origin.lat") onto form fields. */
export function serverFieldErrors(fieldErrors: Record<string, string[]>): TripFormErrors {
  const out: TripFormErrors = {}
  for (const [path, messages] of Object.entries(fieldErrors)) {
    const field = path.split('.')[0]
    if (
      field === 'origin' ||
      field === 'destination' ||
      field === 'departure_at' ||
      field === 'load_weight_lb'
    ) {
      out[field] ??= messages[0]
    }
  }
  return out
}

export function defaultFormValues(now: Date = new Date()): TripFormValues {
  return {
    origin: null,
    destination: null,
    departure: toLocalInputValue(nextFullHour(now)),
    loadWeight: '35000',
    interval: 'auto',
  }
}
