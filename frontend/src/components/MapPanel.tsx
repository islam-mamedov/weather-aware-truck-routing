import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import type { Plan, TripRequest } from '../api/types'
import { useHeatmap } from '../hooks/useHeatmap'
import { buildField } from '../lib/heatField'
import { truckAt } from '../lib/progress'
import { routeName } from '../lib/risk'
import { Legend } from './Legend'
import { TimeSlider } from './TimeSlider'

// The map library is large, so it loads after the form is on screen.
const MapView = lazy(() => import('./MapView'))

/** The slider's reach when the heatmap has not said its own yet. */
const DEFAULT_HOURS = 48
/** How long each hour stays on screen while the forecast plays. */
export const PLAY_STEP_MS = 700
const HOUR_MS = 3_600_000

type Props = {
  plan: Plan | null
  /** The trip the plan is for; the heatmap is asked for the same one. */
  trip: TripRequest | null
  busy: boolean
  selectedRouteId: string | null
  focused: number | null
  onSelectRoute: (routeId: string) => void
  onFocusCheckpoint: (routeId: string, index: number | null) => void
}

type Clock = { plan: Plan | null; hour: number; playing: boolean }

/** The map with everything laid over it: legend, hour slider, heatmap and truck. */
export function MapPanel({
  plan,
  trip,
  busy,
  selectedRouteId,
  focused,
  onSelectRoute,
  onFocusCheckpoint,
}: Props) {
  const { state: heat, retry } = useHeatmap(plan ? trip : null)
  const [shaded, setShaded] = useState(true)

  // The slider starts again at the departure time for every new plan.
  const [clock, setClock] = useState<Clock>({ plan, hour: 0, playing: false })
  let { hour, playing } = clock
  if (clock.plan !== plan) {
    hour = 0
    playing = false
    setClock({ plan, hour, playing })
  }
  const hours = heat.status === 'ready' ? heat.heatmap.hours : DEFAULT_HOURS

  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => {
      setClock((now) => ({ ...now, hour: now.hour >= hours ? 0 : now.hour + 1 }))
    }, PLAY_STEP_MS)
    return () => clearInterval(timer)
  }, [playing, hours])

  // Laying out the grid is done once per heatmap; each hour then only repaints it.
  const field = useMemo(() => (heat.status === 'ready' ? buildField(heat.heatmap) : null), [heat])
  const shownHeat = useMemo(() => (field && shaded ? { field, hour } : null), [field, shaded, hour])

  const route = plan?.routes.find((candidate) => candidate.id === selectedRouteId)
  const truck = useMemo(() => {
    if (!plan || !route) return null
    const position = truckAt(route, Date.parse(plan.departure) + hour * HOUR_MS)
    return position && { ...position, label: hour === 0 ? 'Truck' : `Truck +${hour} h` }
  }, [plan, route, hour])

  let truckNote = ''
  if (plan && route) {
    const name = routeName(plan.routes, route.id)
    truckNote = truck
      ? `${name}: the truck is at mile ${truck.mile.toFixed(0)} of ${route.distance_miles.toFixed(0)}.`
      : `${name}: the truck has arrived.`
  }

  return (
    <main className="map-area" aria-label="Map of the routes">
      <Suspense fallback={<div className="map map--loading">Loading the map…</div>}>
        <MapView
          plan={plan}
          selectedRouteId={selectedRouteId}
          focused={focused}
          heat={shownHeat}
          truck={truck}
          onSelectRoute={onSelectRoute}
          onFocusCheckpoint={onFocusCheckpoint}
        />
      </Suspense>
      <Legend />
      {plan && (
        <TimeSlider
          hours={hours}
          hour={hour}
          onHourChange={(next) => setClock({ plan, hour: next, playing: false })}
          playing={playing}
          onPlayingChange={(next) => setClock({ plan, hour, playing: next })}
          departure={plan.departure}
          heat={heat}
          onRetry={retry}
          shaded={shaded}
          onShadedChange={setShaded}
          truckNote={truckNote}
        />
      )}
      {busy && (
        <div className="map-veil">
          <span className="spinner" aria-hidden="true" /> Planning the trip…
        </div>
      )}
    </main>
  )
}
