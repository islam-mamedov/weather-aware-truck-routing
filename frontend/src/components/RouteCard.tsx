import type { PlannedRoute } from '../api/types'
import { formatDayTime, formatDuration, formatMiles } from '../lib/format'
import { levelKey } from '../lib/risk'
import { RiskBar } from './RiskBar'
import { RiskChip } from './RiskChip'

type Props = {
  route: PlannedRoute
  name: string
  rank: number
  recommended: boolean
  selected: boolean
  onSelect: () => void
}

/** One route option: how long, how far, and how much of it is risky. */
export function RouteCard({ route, name, rank, recommended, selected, onSelect }: Props) {
  const { risk } = route
  return (
    <li className={selected ? 'route-card is-selected' : 'route-card'}>
      <button
        type="button"
        className="route-card-button"
        aria-pressed={selected}
        onClick={onSelect}
      >
        <span className="route-card-head">
          <span className="route-name">{name}</span>
          {recommended ? (
            <span className="badge badge--recommended">Recommended</span>
          ) : (
            <span className="badge">#{rank}</span>
          )}
          {!risk.travel_advised && <span className="badge badge--stop">Travel not advised</span>}
        </span>
        <span className="route-facts">
          <strong>{formatDuration(route.travel_seconds)}</strong>
          <span>{formatMiles(route.distance_miles)}</span>
          <span>Arrive {formatDayTime(route.arrival)}</span>
        </span>
      </button>
      <div className="route-card-risk">
        <p className="route-worst">
          Worst: <RiskChip level={levelKey(risk.worst_level)} />
          {risk.average !== null && (
            <span
              className="route-average"
              title="The average risk over the route's miles, from 0 (all Low) to 4 (all No Travel)."
            >
              Average risk {risk.average.toFixed(2)} of 4
            </span>
          )}
        </p>
        <RiskBar risk={risk} totalMiles={route.distance_miles} />
        {route.generated && (
          <p className="route-note">
            A detour built by steering around part of the main route, because the routing service
            had fewer than three options.
          </p>
        )}
      </div>
    </li>
  )
}
