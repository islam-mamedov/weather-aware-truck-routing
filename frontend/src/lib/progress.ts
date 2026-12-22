import type { PlannedRoute } from '../api/types'

export type TruckPosition = {
  /** [longitude, latitude] */
  position: [number, number]
  mile: number
}

/** How far along the route the truck is at a moment; null before it leaves or after it arrives. */
function mileAt(route: PlannedRoute, time: number): number | null {
  const stops = route.checkpoints
  if (stops.length === 0) return null
  const times = stops.map((stop) => Date.parse(stop.eta))
  if (time < times[0] || time > times[times.length - 1]) return null
  for (let next = 1; next < stops.length; next++) {
    if (time <= times[next]) {
      const span = times[next] - times[next - 1]
      const share = span > 0 ? (time - times[next - 1]) / span : 1
      return stops[next - 1].mile + share * (stops[next].mile - stops[next - 1].mile)
    }
  }
  return stops[stops.length - 1].mile
}

/** The point a share of the way along a line, by distance. */
function pointAlong(path: readonly [number, number][], share: number): [number, number] {
  if (path.length === 1) return path[0]
  // Flat-map distances are fine within one short piece of road.
  const squeeze = Math.cos((path[0][1] * Math.PI) / 180)
  const lengths: number[] = []
  let total = 0
  for (let index = 1; index < path.length; index++) {
    const dx = (path[index][0] - path[index - 1][0]) * squeeze
    const dy = path[index][1] - path[index - 1][1]
    const length = Math.hypot(dx, dy)
    lengths.push(length)
    total += length
  }
  let remaining = Math.min(Math.max(share, 0), 1) * total
  for (let index = 0; index < lengths.length; index++) {
    if (remaining <= lengths[index]) {
      const part = lengths[index] > 0 ? remaining / lengths[index] : 0
      const [x0, y0] = path[index]
      const [x1, y1] = path[index + 1]
      return [x0 + part * (x1 - x0), y0 + part * (y1 - y0)]
    }
    remaining -= lengths[index]
  }
  return path[path.length - 1]
}

/**
 * Where the truck is on a route at a moment (milliseconds since 1970), going
 * by the arrival times at its checkpoints. Null before departure and after arrival.
 */
export function truckAt(route: PlannedRoute, time: number): TruckPosition | null {
  const mile = mileAt(route, time)
  if (mile === null) return null
  const stretch =
    route.stretches.find(
      (candidate) =>
        candidate.path.length > 0 && mile >= candidate.from_mile && mile <= candidate.to_mile,
    ) ?? route.stretches.findLast((candidate) => candidate.path.length > 0)
  if (!stretch) return null
  const length = stretch.to_mile - stretch.from_mile
  const share = length > 0 ? (mile - stretch.from_mile) / length : 0
  return { position: pointAlong(stretch.path, share), mile }
}
