import { ArrowUpDown, Loader2, Route as RouteIcon } from 'lucide-react'
import { useState } from 'react'

import type { Place, TripCreate } from '../../api/types'
import { PlaceAutocomplete } from './PlaceAutocomplete'
import {
  type IntervalChoice,
  MAX_LOAD_LB,
  type TripFormErrors,
  type TripFormValues,
  validateTripForm,
} from './validation'

const INTERVALS: { value: IntervalChoice; label: string }[] = [
  { value: 'auto', label: 'Auto' },
  { value: '10', label: '10 mi' },
  { value: '25', label: '25 mi' },
  { value: '50', label: '50 mi' },
]

interface Props {
  initialValues: TripFormValues
  pending: boolean
  serverErrors: TripFormErrors
  onSubmit: (body: TripCreate) => void
}

export function TripForm({ initialValues, pending, serverErrors, onSubmit }: Props) {
  const [values, setValues] = useState(initialValues)
  const [errors, setErrors] = useState<TripFormErrors>({})
  const [submitted, setSubmitted] = useState(false)

  const update = <K extends keyof TripFormValues>(key: K, value: TripFormValues[K]) => {
    const next = { ...values, [key]: value }
    setValues(next)
    if (submitted) setErrors(validateTripForm(next).errors) // re-validate live after a first attempt
  }

  const swap = () => {
    setValues((v) => ({ ...v, origin: v.destination, destination: v.origin }))
  }

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    const result = validateTripForm(values)
    setErrors(result.errors)
    if (result.body) onSubmit(result.body)
  }

  const shown: TripFormErrors = { ...serverErrors, ...errors }

  return (
    <form onSubmit={submit} noValidate className="space-y-3" aria-label="Plan a trip">
      <div className="relative space-y-3">
        <PlaceAutocomplete
          label="From"
          placeholder="City, address or terminal"
          value={values.origin}
          onChange={(place: Place | null) => update('origin', place)}
          error={shown.origin}
        />
        <PlaceAutocomplete
          label="To"
          placeholder="City, address or terminal"
          value={values.destination}
          onChange={(place: Place | null) => update('destination', place)}
          error={shown.destination}
        />
        <button
          type="button"
          onClick={swap}
          className="absolute top-[62px] right-3 z-10 rounded-full border border-slate-200 bg-white p-1.5 text-slate-500 shadow-sm hover:bg-slate-50 hover:text-slate-800 focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:outline-none"
          aria-label="Swap origin and destination"
          title="Swap"
        >
          <ArrowUpDown className="size-3.5" />
        </button>
      </div>

      <div className="grid grid-cols-[1fr_8.5rem] gap-3">
        <div>
          <label htmlFor="departure" className="mb-1 block text-xs font-medium text-slate-600">
            Departure
          </label>
          <input
            id="departure"
            type="datetime-local"
            value={values.departure}
            onChange={(event) => update('departure', event.target.value)}
            aria-invalid={Boolean(shown.departure_at)}
            aria-describedby={shown.departure_at ? 'departure-error' : undefined}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm shadow-xs outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          />
        </div>
        <div>
          <label htmlFor="load" className="mb-1 block text-xs font-medium text-slate-600">
            Load weight
          </label>
          <div className="relative">
            <input
              id="load"
              type="number"
              inputMode="numeric"
              min={1}
              max={MAX_LOAD_LB}
              step={1000}
              value={values.loadWeight}
              onChange={(event) => update('loadWeight', event.target.value)}
              aria-invalid={Boolean(shown.load_weight_lb)}
              aria-describedby={shown.load_weight_lb ? 'load-error' : undefined}
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-8 pl-2.5 text-sm shadow-xs outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            />
            <span className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-xs text-slate-400">
              lb
            </span>
          </div>
        </div>
      </div>
      {shown.departure_at && (
        <p id="departure-error" className="-mt-2 text-xs text-red-600">
          {shown.departure_at}
        </p>
      )}
      {shown.load_weight_lb && (
        <p id="load-error" className="-mt-2 text-xs text-red-600">
          {shown.load_weight_lb}
        </p>
      )}

      <fieldset>
        <legend className="mb-1 text-xs font-medium text-slate-600">
          Weather checkpoint spacing
        </legend>
        <div className="grid grid-cols-4 rounded-lg bg-slate-100 p-0.5">
          {INTERVALS.map((option) => (
            <label
              key={option.value}
              className={`cursor-pointer rounded-md py-1.5 text-center text-xs font-medium transition has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-blue-300 ${
                values.interval === option.value
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <input
                type="radio"
                name="interval"
                value={option.value}
                checked={values.interval === option.value}
                onChange={() => update('interval', option.value)}
                className="sr-only"
              />
              {option.label}
            </label>
          ))}
        </div>
      </fieldset>

      <button
        type="submit"
        disabled={pending}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-1 focus-visible:outline-none disabled:cursor-wait disabled:bg-blue-400"
      >
        {pending ? <Loader2 className="size-4 animate-spin" /> : <RouteIcon className="size-4" />}
        {pending ? 'Planning…' : 'Find safest route'}
      </button>
    </form>
  )
}
