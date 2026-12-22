import { useId, useState } from 'react'
import type { FieldErrors } from '../api/client'
import type { Place, PlanRequest } from '../api/types'
import { fromLocalInputValue, nextFullHour, timeZoneName, toLocalInputValue } from '../lib/format'
import { PlaceInput } from './PlaceInput'

export const MAX_LOAD_LB = 100_000
const DEFAULT_LOAD_LB = 40_000
const HOUR_MS = 3_600_000
/** The server accepts departures from an hour ago to seven days ahead. */
const MAX_DAYS_AHEAD = 7
const INTERVALS = [10, 25, 50] as const

const EXAMPLES: { name: string; from: Place; to: Place }[] = [
  {
    name: 'Cheyenne to Salt Lake City',
    from: { label: 'Cheyenne, WY', lat: 41.14024, lon: -104.8188 },
    to: { label: 'Salt Lake City, UT', lat: 40.75848, lon: -111.88814 },
  },
  {
    name: 'Denver to Kansas City',
    from: { label: 'Denver, CO', lat: 39.73915, lon: -104.9847 },
    to: { label: 'Kansas City, MO', lat: 39.09973, lon: -94.57857 },
  },
]

export type Trip = { from: Place; to: Place; request: PlanRequest }

type Props = {
  busy: boolean
  /** Problems the server found with the last request, by field. */
  serverErrors: FieldErrors
  onSubmit: (trip: Trip) => void
}

type Errors = Partial<Record<'from' | 'to' | 'departure' | 'load' | 'interval', string>>

function firstMessage(value: FieldErrors[string] | undefined): string | undefined {
  if (value === undefined) return undefined
  if (Array.isArray(value)) return value[0]
  return firstMessage(Object.values(value)[0])
}

function fromServer(fields: FieldErrors): Errors {
  return {
    from: firstMessage(fields.origin),
    to: firstMessage(fields.destination),
    departure: firstMessage(fields.departure),
    load: firstMessage(fields.load_lb),
    interval: firstMessage(fields.interval_miles),
  }
}

export function TripForm({ busy, serverErrors, onSubmit }: Props) {
  const ids = useId()
  const [from, setFrom] = useState<Place | null>(null)
  const [to, setTo] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextFullHour()))
  const [load, setLoad] = useState(String(DEFAULT_LOAD_LB))
  const [spacing, setSpacing] = useState<number | null>(null)
  const [errors, setErrors] = useState<Errors>({})
  // The range the date picker offers, fixed when the form opens.
  const [limits] = useState(() => {
    const now = Date.now()
    return {
      earliest: toLocalInputValue(new Date(now - HOUR_MS)),
      latest: toLocalInputValue(new Date(now + MAX_DAYS_AHEAD * 24 * HOUR_MS)),
    }
  })

  // Show the server's field messages once, when a new answer arrives.
  const [seenServerErrors, setSeenServerErrors] = useState(serverErrors)
  if (serverErrors !== seenServerErrors) {
    setSeenServerErrors(serverErrors)
    setErrors(fromServer(serverErrors))
  }

  function validate(places: { from: Place | null; to: Place | null }): Trip | Errors {
    const found: Errors = {}
    if (!places.from) found.from = 'Pick a starting place from the list.'
    if (!places.to) found.to = 'Pick a destination from the list.'

    const leaving = fromLocalInputValue(departure)
    const now = Date.now()
    if (!leaving) {
      found.departure = 'Enter a departure date and time.'
    } else if (leaving.getTime() < now - HOUR_MS) {
      found.departure = 'The departure time has passed. Pick a later time.'
    } else if (leaving.getTime() > now + MAX_DAYS_AHEAD * 24 * HOUR_MS) {
      found.departure = `Forecasts reach ${MAX_DAYS_AHEAD} days ahead. Pick an earlier time.`
    }

    const pounds = Number(load)
    if (load.trim() === '' || !Number.isFinite(pounds)) {
      found.load = 'Enter the load weight in pounds.'
    } else if (pounds < 0 || pounds > MAX_LOAD_LB) {
      found.load = `Enter a weight from 0 to ${MAX_LOAD_LB.toLocaleString('en-US')} lb.`
    }

    if (Object.keys(found).length > 0 || !places.from || !places.to || !leaving) return found
    return {
      from: places.from,
      to: places.to,
      request: {
        origin: { lat: places.from.lat, lon: places.from.lon },
        destination: { lat: places.to.lat, lon: places.to.lon },
        departure: leaving.toISOString(),
        load_lb: pounds,
        ...(spacing === null ? {} : { interval_miles: spacing }),
      },
    }
  }

  function submit(places: { from: Place | null; to: Place | null }) {
    const result = validate(places)
    if ('request' in result) {
      setErrors({})
      onSubmit(result)
    } else {
      setErrors(result)
    }
  }

  return (
    <form
      className="trip-form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        submit({ from, to })
      }}
    >
      <PlaceInput
        label="From"
        placeholder="City or address"
        value={from}
        onChange={(place) => {
          setFrom(place)
          setErrors((current) => ({ ...current, from: undefined }))
        }}
        error={errors.from}
      />
      <PlaceInput
        label="To"
        placeholder="City or address"
        value={to}
        onChange={(place) => {
          setTo(place)
          setErrors((current) => ({ ...current, to: undefined }))
        }}
        error={errors.to}
      />

      <div className="field-row">
        <div className="field">
          <label htmlFor={`${ids}-departure`}>Departure</label>
          <input
            id={`${ids}-departure`}
            type="datetime-local"
            value={departure}
            min={limits.earliest}
            max={limits.latest}
            aria-invalid={errors.departure ? true : undefined}
            aria-describedby={`${ids}-departure-note`}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field field--narrow">
          <label htmlFor={`${ids}-load`}>Load weight (lb)</label>
          <input
            id={`${ids}-load`}
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_LOAD_LB}
            step={500}
            value={load}
            aria-invalid={errors.load ? true : undefined}
            aria-describedby={errors.load ? `${ids}-load-error` : undefined}
            onChange={(event) => setLoad(event.target.value)}
          />
        </div>
      </div>
      <p id={`${ids}-departure-note`} className={errors.departure ? 'field-error' : 'field-note'}>
        {errors.departure ?? `Your local time (${timeZoneName()}).`}
      </p>
      {errors.load && (
        <p id={`${ids}-load-error`} className="field-error">
          {errors.load}
        </p>
      )}

      <fieldset className="field interval">
        <legend>Check the weather every</legend>
        <div className="segmented">
          <label>
            <input
              type="radio"
              name={`${ids}-interval`}
              checked={spacing === null}
              onChange={() => setSpacing(null)}
            />
            <span>Auto</span>
          </label>
          {INTERVALS.map((miles) => (
            <label key={miles}>
              <input
                type="radio"
                name={`${ids}-interval`}
                checked={spacing === miles}
                onChange={() => setSpacing(miles)}
              />
              <span>{miles} mi</span>
            </label>
          ))}
        </div>
        {errors.interval && <p className="field-error">{errors.interval}</p>}
      </fieldset>

      <button type="submit" className="primary" disabled={busy}>
        {busy ? 'Planning…' : 'Plan trip'}
      </button>

      <p className="examples">
        Try an example:{' '}
        {EXAMPLES.map((example) => (
          <button
            key={example.name}
            type="button"
            className="link"
            disabled={busy}
            onClick={() => {
              setFrom(example.from)
              setTo(example.to)
              submit({ from: example.from, to: example.to })
            }}
          >
            {example.name}
          </button>
        ))}
      </p>
    </form>
  )
}
