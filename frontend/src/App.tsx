import { useState } from 'react'
import type { ApiError } from './api/client'
import type { Plan } from './api/types'
import { CheckpointTable } from './components/CheckpointTable'
import { MapPanel } from './components/MapPanel'
import { RecommendationBanner } from './components/Recommendation'
import { RouteCard } from './components/RouteCard'
import { TripForm, type Trip } from './components/TripForm'
import { usePlan } from './hooks/usePlan'
import { formatFullTime, formatPounds } from './lib/format'
import { routeName } from './lib/risk'

type Selection = { plan: Plan; routeId: string; checkpoint: number | null }

/** A retry can help when the server or a service behind it was busy or unreachable. */
function isWorthRetrying(error: ApiError): boolean {
  return error.status === 0 || error.status === 429 || error.status >= 500
}

const NO_FIELD_ERRORS = {}

export default function App() {
  const { state, plan: requestPlan } = usePlan()
  const plan = state.status === 'ready' ? state.plan : null
  const trip = state.status === 'idle' ? null : state.trip

  // Which route and checkpoint are in view. A new plan starts on its best route.
  const [selection, setSelection] = useState<Selection | null>(null)
  let current = selection
  if (plan && selection?.plan !== plan) {
    current = { plan, routeId: plan.recommendation.order[0], checkpoint: null }
    setSelection(current)
  }
  const selectedRouteId = plan ? (current?.routeId ?? null) : null
  const focused = plan ? (current?.checkpoint ?? null) : null
  const selectedRoute = plan?.routes.find((route) => route.id === selectedRouteId)

  const selectRoute = (routeId: string) => {
    if (plan) setSelection({ plan, routeId, checkpoint: null })
  }
  const focusCheckpoint = (routeId: string, checkpoint: number | null) => {
    if (plan) setSelection({ plan, routeId, checkpoint })
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="app-header">
          <h1>Weather-aware truck routing</h1>
          <p>Compare truck routes by the weather the truck will meet on the way.</p>
        </header>

        <TripForm
          busy={state.status === 'loading'}
          serverErrors={state.status === 'failed' ? state.error.fields : NO_FIELD_ERRORS}
          onSubmit={requestPlan}
        />

        <div className="results" aria-live="polite" aria-busy={state.status === 'loading'}>
          {state.status === 'idle' && (
            <p className="results-empty">
              Enter a trip to see up to three routes, the weather at each checkpoint for the time
              the truck gets there, and the route that is safest for the load.
            </p>
          )}

          {state.status === 'loading' && <Loading trip={state.trip} />}

          {state.status === 'failed' && (
            <div className="banner banner--stop" role="alert">
              <h2>The trip could not be planned</h2>
              <p>{state.error.message}</p>
              {isWorthRetrying(state.error) && (
                <button type="button" className="secondary" onClick={() => requestPlan(state.trip)}>
                  Try again
                </button>
              )}
            </div>
          )}

          {plan && trip && (
            <>
              <p className="trip-summary">
                <strong>
                  {trip.from.label} to {trip.to.label}
                </strong>
                <br />
                Leaving {formatFullTime(plan.departure)} with {formatPounds(plan.load_lb)}
              </p>
              <RecommendationBanner plan={plan} />
              <section>
                <h2 className="section-title">
                  {plan.routes.length === 1 ? '1 route' : `${plan.routes.length} routes`}, best
                  first
                </h2>
                <ol className="route-list">
                  {plan.recommendation.order.map((routeId, index) => {
                    const route = plan.routes.find((candidate) => candidate.id === routeId)
                    if (!route) return null
                    return (
                      <RouteCard
                        key={route.id}
                        route={route}
                        name={routeName(plan.routes, route.id)}
                        rank={index + 1}
                        recommended={plan.recommendation.route_id === route.id}
                        selected={route.id === selectedRouteId}
                        onSelect={() => selectRoute(route.id)}
                      />
                    )
                  })}
                </ol>
              </section>
              {selectedRoute && (
                <CheckpointTable
                  route={selectedRoute}
                  name={routeName(plan.routes, selectedRoute.id)}
                  intervalMiles={plan.interval_miles}
                  widenedFrom={plan.interval_widened_from}
                  focused={focused}
                  onFocus={(index) => focusCheckpoint(selectedRoute.id, index)}
                />
              )}
            </>
          )}
        </div>
      </aside>

      <MapPanel
        plan={plan}
        trip={trip?.request ?? null}
        busy={state.status === 'loading'}
        selectedRouteId={selectedRouteId}
        focused={focused}
        onSelectRoute={selectRoute}
        onFocusCheckpoint={focusCheckpoint}
      />
    </div>
  )
}

function Loading({ trip }: { trip: Trip }) {
  return (
    <div className="loading" role="status">
      <p>
        <span className="spinner" aria-hidden="true" /> Finding truck routes from{' '}
        <strong>{trip.from.label}</strong> to <strong>{trip.to.label}</strong> and checking the
        weather along each one.
      </p>
      <p className="section-note">
        Most trips take a few seconds; a coast-to-coast trip can take half a minute.
      </p>
      <div className="skeleton" />
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  )
}
