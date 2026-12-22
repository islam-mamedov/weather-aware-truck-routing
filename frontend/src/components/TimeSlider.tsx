import { useId } from 'react'
import type { HeatmapState } from '../hooks/useHeatmap'
import { formatHoursAfter } from '../lib/format'

const TICK_EVERY_HOURS = 12

type Props = {
  /** The last hour of the slider; it starts at 0, the departure time. */
  hours: number
  hour: number
  onHourChange: (hour: number) => void
  playing: boolean
  onPlayingChange: (playing: boolean) => void
  /** The departure time, ISO 8601. */
  departure: string
  heat: HeatmapState
  onRetry: () => void
  shaded: boolean
  onShadedChange: (shaded: boolean) => void
  /** Where the selected route's truck is at this hour, in words. */
  truckNote: string
}

function offsetLabel(hour: number): string {
  if (hour === 0) return 'departure'
  return `${hour} ${hour === 1 ? 'hour' : 'hours'} after departure`
}

/** The 0 to 48 hour slider that moves the heatmap, and the truck, through time. */
export function TimeSlider({
  hours,
  hour,
  onHourChange,
  playing,
  onPlayingChange,
  departure,
  heat,
  onRetry,
  shaded,
  onShadedChange,
  truckNote,
}: Props) {
  const id = useId()
  const ticks = Array.from(
    { length: Math.floor(hours / TICK_EVERY_HOURS) + 1 },
    (_, index) => index * TICK_EVERY_HOURS,
  )
  const moment = formatHoursAfter(departure, hour)

  return (
    <section className="time-slider" aria-label="Forecast hour">
      <div className="time-slider-head">
        <button
          type="button"
          className="play"
          aria-label={playing ? 'Pause the forecast' : 'Play the forecast hour by hour'}
          onClick={() => onPlayingChange(!playing)}
        >
          <span className={playing ? 'icon-pause' : 'icon-play'} aria-hidden="true" />
        </button>
        <p className="time-slider-now">
          <strong>{moment}</strong>
          <span>{hour === 0 ? 'Departure' : `+${hour} h`}</span>
        </p>
        <label className="time-slider-toggle">
          <input
            type="checkbox"
            checked={shaded}
            onChange={(event) => onShadedChange(event.target.checked)}
          />
          Weather shading
        </label>
      </div>

      <input
        id={id}
        className="time-slider-range"
        type="range"
        min={0}
        max={hours}
        step={1}
        value={hour}
        list={`${id}-ticks`}
        aria-label="Hours after departure"
        aria-valuetext={`${moment}, ${offsetLabel(hour)}`}
        onChange={(event) => onHourChange(Number(event.target.value))}
      />
      <datalist id={`${id}-ticks`}>
        {ticks.map((tick) => (
          <option key={tick} value={tick} />
        ))}
      </datalist>
      <div className="time-slider-ticks" aria-hidden="true">
        {ticks.map((tick) => (
          <span key={tick}>{tick === 0 ? 'Leave' : `+${tick} h`}</span>
        ))}
      </div>

      <p className="time-slider-note">
        {truckNote}{' '}
        {heat.status === 'loading' && (
          <span role="status">
            <span className="spinner" aria-hidden="true" />
            Loading the area weather…
          </span>
        )}
        {heat.status === 'failed' && (
          <span role="alert">
            {heat.message}{' '}
            <button type="button" className="link" onClick={onRetry}>
              Try again
            </button>
          </span>
        )}
        {heat.status === 'ready' &&
          shaded &&
          'The shading is the risk for this load across the area at this hour; route colours are the risk when the truck gets there.'}
      </p>
    </section>
  )
}
