import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import type { Plan, PlannedRoute } from '../api/types'
import { levelKey, type LevelKey } from './risk'

export type StretchProperties = { routeId: string; level: LevelKey }
export type CheckpointProperties = StretchProperties & { index: number }

/** Every route as risk-coloured pieces of line, one piece per checkpoint. */
export function stretchFeatures(plan: Plan): FeatureCollection<LineString, StretchProperties> {
  const features: Feature<LineString, StretchProperties>[] = []
  for (const route of plan.routes) {
    for (const stretch of route.stretches) {
      if (stretch.path.length < 2) continue
      features.push({
        type: 'Feature',
        geometry: { type: 'LineString', coordinates: stretch.path },
        properties: {
          routeId: route.id,
          level: levelKey(stretch.level),
        },
      })
    }
  }
  return { type: 'FeatureCollection', features }
}

export function checkpointFeatures(plan: Plan): FeatureCollection<Point, CheckpointProperties> {
  const features: Feature<Point, CheckpointProperties>[] = []
  for (const route of plan.routes) {
    route.checkpoints.forEach((checkpoint, index) => {
      features.push({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [checkpoint.lon, checkpoint.lat] },
        properties: {
          routeId: route.id,
          index,
          level: levelKey(checkpoint.risk?.level ?? null),
        },
      })
    })
  }
  return { type: 'FeatureCollection', features }
}

/** [west, south, east, north] around every route of the plan. */
export function planBounds(plan: Plan): [number, number, number, number] {
  let west = Infinity
  let south = Infinity
  let east = -Infinity
  let north = -Infinity
  for (const route of plan.routes) {
    for (const stretch of route.stretches) {
      for (const [lon, lat] of stretch.path) {
        if (lon < west) west = lon
        if (lon > east) east = lon
        if (lat < south) south = lat
        if (lat > north) north = lat
      }
    }
  }
  return [west, south, east, north]
}

type Position = [number, number]

const LABEL_SAMPLES = 150

/** Up to `limit` points spread evenly along a route's line, as [longitude, latitude]. */
function samplePath(route: PlannedRoute, limit: number): Position[] {
  const points = route.stretches.flatMap((stretch) => stretch.path)
  const step = Math.max(1, Math.ceil(points.length / limit))
  return points.filter((_, index) => index % step === 0)
}

function squaredDistance(a: Position, b: Position): number {
  // Good enough to compare distances between nearby points on one map.
  const dLat = a[1] - b[1]
  const dLon = (a[0] - b[0]) * Math.cos((a[1] * Math.PI) / 180)
  return dLat * dLat + dLon * dLon
}

/**
 * Where to put a route's name on the map, as [longitude, latitude]: the point
 * of the route that is furthest from every other route, so the names of routes
 * that share road do not pile up. Null for a route with no line.
 */
export function labelAnchor(route: PlannedRoute, others: readonly PlannedRoute[]): Position | null {
  const points = samplePath(route, LABEL_SAMPLES)
  if (points.length === 0) return null
  const rivals = others.flatMap((other) => samplePath(other, LABEL_SAMPLES))

  let best = points[Math.floor(points.length / 2)]
  let bestGap = -1
  for (const point of rivals.length > 0 ? points : []) {
    let gap = Infinity
    for (const rival of rivals) gap = Math.min(gap, squaredDistance(point, rival))
    if (gap > bestGap) {
      best = point
      bestGap = gap
    }
  }
  return best
}
