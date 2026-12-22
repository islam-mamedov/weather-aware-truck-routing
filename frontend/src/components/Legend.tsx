import { LEVEL_COLOR, LEVEL_KEYS, LEVEL_LABEL } from '../lib/risk'

/** The key to the map's colours. */
export function Legend() {
  return (
    <div className="legend" aria-label="Risk levels on the map">
      <span className="legend-title">Weather risk</span>
      <ul>
        {LEVEL_KEYS.map((level) => (
          <li key={level}>
            <span
              className="legend-line"
              style={{ background: LEVEL_COLOR[level] }}
              aria-hidden="true"
            />
            {LEVEL_LABEL[level]}
          </li>
        ))}
      </ul>
    </div>
  )
}
