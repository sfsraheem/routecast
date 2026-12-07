import { useCallback, useEffect, useState } from 'react'

export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(timer)
  }, [value, delayMs])
  return debounced
}

const TRIP_PARAM = 'trip'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function readTripId(): string | null {
  const id = new URLSearchParams(window.location.search).get(TRIP_PARAM)
  return id && UUID.test(id) ? id : null
}

/** The open trip lives in the URL (?trip=<id>), so plans can be shared and survive reloads. */
export function useTripIdParam(): [string | null, (id: string | null) => void] {
  const [tripId, setTripIdState] = useState(readTripId)

  useEffect(() => {
    const onPop = () => setTripIdState(readTripId())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const setTripId = useCallback((id: string | null) => {
    const url = new URL(window.location.href)
    if (id) url.searchParams.set(TRIP_PARAM, id)
    else url.searchParams.delete(TRIP_PARAM)
    window.history.pushState(null, '', url)
    setTripIdState(id)
  }, [])

  return [tripId, setTripId]
}

/** Seconds since ``active`` became true (0 while inactive). */
export function useElapsedSeconds(active: boolean): number {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    if (!active) return
    const started = Date.now()
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 250)
    return () => {
      clearInterval(timer)
      setElapsed(0)
    }
  }, [active])
  return elapsed
}

const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'

/** Whether the viewer asked the OS to minimise animation. */
export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => typeof window.matchMedia === 'function' && window.matchMedia(REDUCED_MOTION).matches,
  )
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const query = window.matchMedia(REDUCED_MOTION)
    const onChange = () => setReduced(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])
  return reduced
}
