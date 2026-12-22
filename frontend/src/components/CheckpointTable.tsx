import { useEffect, useRef } from 'react'
import type { Checkpoint, PlannedRoute } from '../api/types'
import { formatDayTime, formatMiles } from '../lib/format'
import { LEVEL_LABEL, levelKey } from '../lib/risk'
import { RiskChip } from './RiskChip'

type Props = {
  route: PlannedRoute
  name: string
  intervalMiles: number
  /** The spacing asked for, when the trip was too long for it; null otherwise. */
  widenedFrom: number | null
  /** Index of the checkpoint shown on the map, if any. */
  focused: number | null
  onFocus: (index: number | null) => void
}

/** What pushed a checkpoint above Low, for example "wind, with this load". */
function cause(checkpoint: Checkpoint): string | undefined {
  const risk = checkpoint.risk
  if (!risk || risk.level === 'low') return undefined
  const causes = (['wind', 'rain', 'snow'] as const).filter((kind) => risk[kind] === risk.level)
  if (causes.length === 0) return undefined
  const text = causes.join(' and ')
  return risk.raised_by_load && causes.includes('wind') ? `${text}, with this load` : text
}

/** Every checkpoint of one route: when the truck gets there and what it meets. */
export function CheckpointTable({
  route,
  name,
  intervalMiles,
  widenedFrom,
  focused,
  onFocus,
}: Props) {
  // A checkpoint picked on the map may be far down the table: bring its row into view.
  const focusedRow = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    focusedRow.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [focused, route.id])

  return (
    <section className="checkpoints">
      <h2>{name} checkpoints</h2>
      <p className="section-note">
        Weather every {intervalMiles} miles, for the hour the truck arrives. Select a row to see it
        on the map.
      </p>
      {widenedFrom !== null && (
        <p className="section-note section-note--notice" role="note">
          This trip is too long to check every {widenedFrom} miles, so the weather was checked every{' '}
          {intervalMiles} miles.
        </p>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">Arrival</th>
              <th scope="col" className="number">
                Gusts <span className="unit">mph</span>
              </th>
              <th scope="col" className="number">
                Rain <span className="unit">in/hr</span>
              </th>
              <th scope="col" className="number">
                Snow <span className="unit">in/hr</span>
              </th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((checkpoint, index) => {
              const level = levelKey(checkpoint.risk?.level ?? null)
              const weather = checkpoint.weather
              return (
                <tr
                  key={checkpoint.mile}
                  ref={index === focused ? focusedRow : undefined}
                  className={index === focused ? 'is-focused' : undefined}
                  onClick={() => onFocus(index === focused ? null : index)}
                >
                  <td>
                    <button
                      type="button"
                      className="row-button"
                      aria-pressed={index === focused}
                      aria-label={`Mile ${formatMiles(checkpoint.mile)}, ${LEVEL_LABEL[level]}: show on map`}
                    >
                      {checkpoint.mile.toFixed(0)}
                    </button>
                  </td>
                  <td className="nowrap">{formatDayTime(checkpoint.eta)}</td>
                  <td className="number">{weather ? weather.wind_gust_mph.toFixed(0) : '–'}</td>
                  <td className="number">{weather ? weather.rain_in_per_hr.toFixed(2) : '–'}</td>
                  <td className="number">{weather ? weather.snow_in_per_hr.toFixed(2) : '–'}</td>
                  <td>
                    <RiskChip level={level} note={cause(checkpoint)} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
