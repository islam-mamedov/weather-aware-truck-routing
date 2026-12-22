const MILES = new Intl.NumberFormat('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const WHOLE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

export function formatMiles(miles: number): string {
  return `${MILES.format(miles)} mi`
}

export function formatPounds(pounds: number): string {
  return `${WHOLE.format(pounds)} lb`
}

/** 22560 seconds becomes "6 h 16 min"; under an hour, "42 min". */
export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} min`
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`
}

export function formatWind(mph: number): string {
  return `${WHOLE.format(mph)} mph`
}

/** Rain and snow rates: two decimals, because the risk bands are set in hundredths. */
export function formatRate(inchesPerHour: number): string {
  return `${inchesPerHour.toFixed(2)} in/hr`
}

const TIME = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' })
const DAY_TIME = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})
const FULL = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
})

/** All times are shown in the browser's own time zone. */
export function formatTime(iso: string): string {
  return TIME.format(new Date(iso))
}

export function formatDayTime(iso: string): string {
  return DAY_TIME.format(new Date(iso))
}

const HOUR_MS = 3_600_000

/** The moment a number of hours after a time, as "Tue 10:00 PM". */
export function formatHoursAfter(iso: string, hours: number): string {
  return DAY_TIME.format(new Date(Date.parse(iso) + hours * HOUR_MS))
}

export function formatFullTime(iso: string): string {
  return FULL.format(new Date(iso))
}

/** The browser's time zone as people write it, for example "Mountain Standard Time". */
export function timeZoneName(at: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', { timeZoneName: 'long' }).formatToParts(at)
  return parts.find((part) => part.type === 'timeZoneName')?.value ?? 'local time'
}

const two = (value: number) => String(value).padStart(2, '0')

/** A date as a `datetime-local` input wants it: local wall-clock time, no zone. */
export function toLocalInputValue(date: Date): string {
  return (
    `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}` +
    `T${two(date.getHours())}:${two(date.getMinutes())}`
  )
}

/** Reads a `datetime-local` value as local time. Null when it is not a date. */
export function fromLocalInputValue(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value)) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

/** The start of the next hour, a sensible default departure. */
export function nextFullHour(now: Date = new Date()): Date {
  const date = new Date(now)
  date.setMinutes(0, 0, 0)
  date.setHours(date.getHours() + 1)
  return date
}
