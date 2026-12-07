import { Loader2, MapPin } from 'lucide-react'
import { useId, useState } from 'react'

import { usePlaceSearch } from '../../api/queries'
import type { Place } from '../../api/types'
import { useDebouncedValue } from '../../lib/hooks'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  placeholder?: string
  error?: string
}

/** Accessible combobox (WAI-ARIA 1.2 pattern) backed by the geocode endpoint. */
export function PlaceAutocomplete({ label, value, onChange, placeholder, error }: Props) {
  const id = useId()
  const listId = `${id}-list`
  const [text, setText] = useState(value?.label ?? '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const query = useDebouncedValue(text, 250)
  // Search only for settled input (debounce caught up) while the user is choosing a
  // new place — never for a stale query or the label of an already chosen place.
  const settled = query === text
  const search = usePlaceSearch(open && !value && settled ? query : '')
  const results = search.data ?? []

  // Show the label when a place is set from outside (swap, prefill). Clearing the
  // value (because the user is typing) must not wipe what they typed.
  const [shownValue, setShownValue] = useState(value)
  if (value !== shownValue) {
    setShownValue(value)
    if (value) setText(value.label)
  }

  const choose = (place: Place) => {
    onChange(place)
    setText(place.label)
    setOpen(false)
  }

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      if (results.length) {
        const step = event.key === 'ArrowDown' ? 1 : -1
        setActive((i) => (i + step + results.length) % results.length)
      }
    } else if (event.key === 'Enter' && open && results[active]) {
      event.preventDefault()
      choose(results[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const showList = open && text.trim().length >= 2
  const errorId = `${id}-error`

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">
        {label}
      </label>
      <div className="relative">
        <MapPin
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-slate-400"
          aria-hidden
        />
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          value={text}
          placeholder={placeholder}
          onChange={(event) => {
            setText(event.target.value)
            setActive(0)
            setOpen(true)
            if (value) onChange(null) // typed text no longer matches the chosen place
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
          className={`w-full rounded-lg border bg-white py-2 pr-8 pl-8 text-sm shadow-xs outline-none placeholder:text-slate-500 focus:ring-2 ${
            error
              ? 'border-red-400 focus:ring-red-200'
              : 'border-slate-300 focus:border-blue-500 focus:ring-blue-100'
          }`}
        />
        {search.isFetching && showList && (
          <Loader2
            className="absolute top-1/2 right-2.5 size-4 -translate-y-1/2 animate-spin text-slate-400"
            aria-label="Searching"
          />
        )}
      </div>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label={`${label} suggestions`}
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {results.map((place, i) => (
            <li
              key={`${place.label}-${place.lat}-${place.lng}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(event) => event.preventDefault()} // keep focus in the input
              onClick={() => choose(place)}
              onMouseEnter={() => setActive(i)}
              className={`cursor-pointer px-3 py-2 ${i === active ? 'bg-blue-50 text-blue-900' : 'text-slate-700'}`}
            >
              {place.label}
            </li>
          ))}
          {settled && !search.isFetching && results.length === 0 && (
            <li className="px-3 py-2 text-slate-500" role="presentation">
              {search.isError ? 'Search is unavailable right now' : 'No matching places'}
            </li>
          )}
        </ul>
      )}
      {error && (
        <p id={errorId} className="mt-1 text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  )
}
