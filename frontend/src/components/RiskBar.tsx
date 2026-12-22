import type { RouteRisk } from '../api/types'
import { formatMiles } from '../lib/format'
import { LEVEL_COLOR, LEVEL_KEYS, LEVEL_LABEL } from '../lib/risk'

/** A route's miles at each risk level, as one bar and a list that says the same. */
export function RiskBar({ risk, totalMiles }: { risk: RouteRisk; totalMiles: number }) {
  const parts = LEVEL_KEYS.map((level) => ({ level, miles: risk.miles[level] })).filter(
    (part) => part.miles > 0,
  )
  const summary = parts
    .map((part) => `${formatMiles(part.miles)} ${LEVEL_LABEL[part.level]}`)
    .join(', ')

  return (
    <div className="risk-bar-block">
      <div className="risk-bar" role="img" aria-label={`Miles by risk level: ${summary}`}>
        {parts.map((part) => (
          <span
            key={part.level}
            className="risk-bar-part"
            title={`${LEVEL_LABEL[part.level]}: ${formatMiles(part.miles)}`}
            style={{
              flexGrow: part.miles / Math.max(totalMiles, 0.1),
              background: LEVEL_COLOR[part.level],
            }}
          />
        ))}
      </div>
      <ul className="risk-miles">
        {parts.map((part) => (
          <li key={part.level}>
            <span
              className="chip-mark"
              style={{ background: LEVEL_COLOR[part.level] }}
              aria-hidden="true"
            />
            {LEVEL_LABEL[part.level]} <strong>{formatMiles(part.miles)}</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}
