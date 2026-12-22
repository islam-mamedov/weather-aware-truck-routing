export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export type LatLon = { lat: number; lon: number }

export type Place = LatLon & { label: string }

export type Weather = {
  wind_gust_mph: number
  wind_speed_mph: number | null
  rain_in_per_hr: number
  snow_in_per_hr: number
}

export type CheckpointRisk = {
  level: RiskLevel
  wind: RiskLevel
  rain: RiskLevel
  snow: RiskLevel
  /** True when the load weight raised the wind level above the plain wind table. */
  raised_by_load: boolean
}

export type Checkpoint = LatLon & {
  mile: number
  eta: string
  /** Null when there is no forecast for the hour the truck arrives. */
  weather: Weather | null
  risk: CheckpointRisk | null
}

/** The piece of road one checkpoint stands for. */
export type Stretch = {
  from_mile: number
  to_mile: number
  level: RiskLevel | null
  /** Points as [longitude, latitude]. */
  path: [number, number][]
}

export type RouteRisk = {
  worst_level: RiskLevel | null
  average: number | null
  travel_advised: boolean
  miles: Record<RiskLevel | 'no_forecast', number>
}

export type PlannedRoute = {
  id: string
  /** True when the route was built by steering around part of another route. */
  generated: boolean
  distance_miles: number
  travel_seconds: number
  arrival: string
  risk: RouteRisk
  checkpoints: Checkpoint[]
  stretches: Stretch[]
}

export type Criterion = 'no_travel' | 'severe_miles' | 'high_miles' | 'average_risk' | 'travel_time'

export type Recommendation = {
  status: 'recommended' | 'do_not_travel' | 'no_forecast'
  route_id: string | null
  /** The rule that separated the best route from the runner-up; null if nothing did. */
  decided_by: Criterion | null
  /** Route ids, best first. */
  order: string[]
}

export type Plan = {
  departure: string
  load_lb: number
  interval_miles: number
  /**
   * The spacing that was asked for, when the trip was too long to check that
   * finely and `interval_miles` is wider. Null when the plan uses what was asked.
   */
  interval_widened_from: number | null
  routes: PlannedRoute[]
  recommendation: Recommendation
}

export type PlanRequest = {
  origin: LatLon
  destination: LatLon
  /** ISO 8601 with a time zone. */
  departure: string
  load_lb: number
  interval_miles?: number
}

/** A trip as both the plan and the heatmap need it. */
export type TripRequest = Omit<PlanRequest, 'interval_miles'>

export type HeatCell = LatLon & {
  /**
   * One risk score per hour after departure, hour 0 first; null when there is
   * no forecast for that hour. The whole part is the risk level (0 Low to 4
   * No Travel) and the fraction is how far through that level's band the
   * weather is: 1.5 is the middle of Moderate.
   */
  scores: (number | null)[]
}

/** Weather risk on a grid around the routes, for each hour after departure. */
export type Heatmap = {
  departure: string
  load_lb: number
  /** The last hour; with hour 0 that makes `hours + 1` moments. */
  hours: number
  /** The spacing of the grid points, in degrees. */
  cell_degrees: number
  cells: HeatCell[]
}
