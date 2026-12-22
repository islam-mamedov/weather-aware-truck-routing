import type { Plan, PlannedRoute } from '../api/types'
import { formatMiles } from '../lib/format'
import { LEVEL_LABEL, recommendationReason, routeName } from '../lib/risk'

/** The best route can still be a rough drive: its Severe miles, or else its High miles. */
function worstMiles(route: PlannedRoute): { level: 'severe' | 'high'; miles: number } | null {
  for (const level of ['severe', 'high'] as const) {
    const miles = route.risk.miles[level]
    if (miles > 0) return { level, miles }
  }
  return null
}

/** The headline: which route to take, or why none can be recommended. */
export function RecommendationBanner({ plan }: { plan: Plan }) {
  const { recommendation, routes } = plan
  const best = recommendation.order[0]

  if (recommendation.status === 'do_not_travel') {
    return (
      <section className="banner banner--stop" role="status">
        <h2>Do not travel at this time</h2>
        <p>
          Every route has a stretch where travel is not advised for this load. Try a later departure
          or a lighter load. {routeName(routes, best)} has the least of it.
        </p>
      </section>
    )
  }
  if (recommendation.status === 'no_forecast' || recommendation.route_id === null) {
    return (
      <section className="banner banner--unknown" role="status">
        <h2>No recommendation</h2>
        <p>
          There is no forecast yet for the hours of this trip, so the routes cannot be compared on
          weather. Try an earlier departure.
        </p>
      </section>
    )
  }
  const recommended = routes.find((route) => route.id === recommendation.route_id)
  const caution = recommended ? worstMiles(recommended) : null
  return (
    <section className="banner banner--recommended" role="status">
      <h2>Take {routeName(routes, recommendation.route_id)}</h2>
      <p>{recommendationReason(recommendation, routes.length)}</p>
      {caution && (
        <p className="banner-caution">
          It still has {formatMiles(caution.miles)} of {LEVEL_LABEL[caution.level]} conditions.
        </p>
      )}
    </section>
  )
}
