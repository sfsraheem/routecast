/** Display formatting. Times are shown in the viewer's time zone with its abbreviation. */

export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours && minutes) return `${hours} h ${minutes} min`
  if (hours) return `${hours} h`
  return `${minutes} min`
}

export function formatMiles(miles: number): string {
  if (miles === 0) return '0 mi'
  if (miles < 10) return `${miles.toFixed(1)} mi`
  return `${Math.round(miles).toLocaleString('en-US')} mi`
}

const dateTime = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
})

const shortTime = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

/** "Tue, Dec 8, 2:20 PM CST" */
export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso))
}

/** "Tue 2:20 PM" — compact, for tables. */
export function formatShortTime(iso: string): string {
  return shortTime.format(new Date(iso)).replace(',', '')
}

export function formatWind(mph: number, gust: number | null): string {
  const base = `${Math.round(mph)} mph`
  return gust === null ? base : `${base} (gusts ${Math.round(gust)})`
}

export function formatRate(inchesPerHour: number): string {
  return inchesPerHour === 0 ? '0 in/hr' : `${inchesPerHour.toFixed(2)} in/hr`
}

export function formatPounds(lb: number): string {
  return `${lb.toLocaleString('en-US')} lb`
}

/** Value for <input type="datetime-local"> in the viewer's zone, e.g. "2026-12-08T14:00". */
export function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

/** The next full hour from ``now`` — a sensible default departure. */
export function nextFullHour(now: Date = new Date()): Date {
  const d = new Date(now)
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + 1)
  return d
}
