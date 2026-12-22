import type {
  Checkpoint,
  HeatCell,
  Heatmap,
  Plan,
  PlannedRoute,
  RiskLevel,
  RouteRisk,
} from '../api/types'

const NO_MILES: RouteRisk['miles'] = {
  low: 0,
  moderate: 0,
  high: 0,
  severe: 0,
  no_travel: 0,
  no_forecast: 0,
}

export function makeCheckpoint(
  mile: number,
  level: RiskLevel | null = 'low',
  overrides: Partial<Checkpoint> = {},
): Checkpoint {
  return {
    mile,
    lat: 40 + mile / 100,
    lon: -105,
    eta: '2026-12-23T13:00:00Z',
    weather:
      level === null
        ? null
        : { wind_gust_mph: 12, wind_speed_mph: 6, rain_in_per_hr: 0, snow_in_per_hr: 0 },
    risk:
      level === null
        ? null
        : { level, wind: level, rain: 'low', snow: 'low', raised_by_load: false },
    ...overrides,
  }
}

export function makeRoute(id: string, overrides: Partial<PlannedRoute> = {}): PlannedRoute {
  const checkpoints = overrides.checkpoints ?? [makeCheckpoint(0), makeCheckpoint(25)]
  return {
    id,
    generated: false,
    distance_miles: 100,
    travel_seconds: 6000,
    arrival: '2026-12-23T14:40:00Z',
    risk: {
      worst_level: 'low',
      average: 0,
      travel_advised: true,
      miles: { ...NO_MILES, low: 100 },
    },
    checkpoints,
    stretches: checkpoints.map((checkpoint) => ({
      from_mile: checkpoint.mile,
      to_mile: checkpoint.mile + 25,
      level: checkpoint.risk?.level ?? null,
      path: [
        [checkpoint.lon, checkpoint.lat],
        [checkpoint.lon, checkpoint.lat + 0.25],
      ],
    })),
    ...overrides,
  }
}

export function riskWith(
  worst: RiskLevel,
  miles: Partial<RouteRisk['miles']>,
  average = 1,
): RouteRisk {
  return {
    worst_level: worst,
    average,
    travel_advised: worst !== 'no_travel',
    miles: { ...NO_MILES, ...miles },
  }
}

/** Three routes; the second listed, route-2, is the best. */
export function makePlan(overrides: Partial<Plan> = {}): Plan {
  return {
    departure: '2026-12-23T13:00:00Z',
    load_lb: 42000,
    interval_miles: 25,
    interval_widened_from: null,
    routes: [
      makeRoute('route-1', {
        distance_miles: 100,
        travel_seconds: 6000,
        risk: riskWith('severe', { low: 60, severe: 40 }, 1.2),
        checkpoints: [
          makeCheckpoint(0),
          makeCheckpoint(25, 'severe', {
            weather: {
              wind_gust_mph: 38,
              wind_speed_mph: 25,
              rain_in_per_hr: 0.02,
              snow_in_per_hr: 0,
            },
            risk: {
              level: 'severe',
              wind: 'severe',
              rain: 'low',
              snow: 'low',
              raised_by_load: true,
            },
          }),
        ],
      }),
      makeRoute('route-2', {
        distance_miles: 120,
        travel_seconds: 7800,
        risk: riskWith('moderate', { low: 90, moderate: 30 }, 0.25),
        checkpoints: [makeCheckpoint(0), makeCheckpoint(25, 'moderate'), makeCheckpoint(50)],
      }),
      makeRoute('route-3', {
        generated: true,
        distance_miles: 140,
        travel_seconds: 9000,
        risk: riskWith('high', { low: 100, high: 40 }, 0.57),
      }),
    ],
    recommendation: {
      status: 'recommended',
      route_id: 'route-2',
      decided_by: 'severe_miles',
      order: ['route-2', 'route-3', 'route-1'],
    },
    ...overrides,
  }
}

/**
 * A heatmap on a 0.5 degree grid: two columns and three rows around the
 * fixture routes, each place at the middle of one level for all 49 hours.
 */
export function makeHeatmap(overrides: Partial<Heatmap> = {}): Heatmap {
  const cell = (lat: number, lon: number, score: number): HeatCell => ({
    lat,
    lon,
    scores: Array<number>(49).fill(score),
  })
  return {
    departure: '2026-12-23T13:00:00Z',
    load_lb: 42000,
    hours: 48,
    cell_degrees: 0.5,
    cells: [
      cell(40, -105.5, 0.5),
      cell(40, -105, 0.5),
      cell(40.5, -105.5, 1.5),
      cell(40.5, -105, 2.5),
      cell(41, -105.5, 3.5),
      cell(41, -105, 4),
    ],
    ...overrides,
  }
}
