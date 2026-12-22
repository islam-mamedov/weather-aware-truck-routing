import type { Criterion, PlannedRoute, Recommendation, RiskLevel } from '../api/types'

/** Every level, from safest to worst, plus the "no forecast" state. */
export type LevelKey = RiskLevel | 'no_forecast'

export const RISK_LEVELS: readonly RiskLevel[] = ['low', 'moderate', 'high', 'severe', 'no_travel']
export const LEVEL_KEYS: readonly LevelKey[] = [...RISK_LEVELS, 'no_forecast']

export const LEVEL_LABEL: Record<LevelKey, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
  no_forecast: 'No forecast',
}

/**
 * One colour per level, checked for colour-blind viewers: every pair,
 * including the grey for "no forecast", stays distinguishable under the three
 * common kinds of colour blindness. A darker grey failed that check against
 * Low, which is the one mix-up that must not happen. The colour is never the
 * only signal: each use also carries the level's name.
 */
export const LEVEL_COLOR: Record<LevelKey, string> = {
  low: '#1a9a8a',
  moderate: '#f5c518',
  high: '#f07d1a',
  severe: '#d6263c',
  no_travel: '#541675',
  no_forecast: '#b0b6bf',
}

export function levelKey(level: RiskLevel | null): LevelKey {
  return level ?? 'no_forecast'
}

/** Routes are named by letter, in the order the server lists them. */
export function routeName(routes: readonly PlannedRoute[], routeId: string): string {
  const index = routes.findIndex((route) => route.id === routeId)
  return `Route ${routeLetter(index)}`
}

export function routeLetter(index: number): string {
  return String.fromCharCode('A'.charCodeAt(0) + Math.max(index, 0))
}

const DECIDED_BY: Record<Criterion, string> = {
  no_travel: 'The next best route has more road where travel is not advised.',
  severe_miles: 'It has fewer Severe miles than the next best route.',
  high_miles: 'It ties the next best route on Severe miles and has fewer High miles.',
  average_risk:
    'It ties the next best route on Severe and High miles and has a lower average risk.',
  travel_time: 'It matches the next best route on weather risk and is faster.',
}

/** Why the best route came out ahead of the runner-up, in a sentence. */
export function recommendationReason(recommendation: Recommendation, routeCount: number): string {
  if (routeCount < 2) return 'It is the only truck route found for this trip.'
  if (recommendation.decided_by === null) {
    return 'It ties the next best route on every measure; it is the one the routing service prefers.'
  }
  return DECIDED_BY[recommendation.decided_by]
}
