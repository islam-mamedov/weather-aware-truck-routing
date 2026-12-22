import { expect, test } from 'vitest'
import type { Criterion, Recommendation } from '../api/types'
import { makePlan } from '../test/fixtures'
import {
  LEVEL_COLOR,
  LEVEL_KEYS,
  LEVEL_LABEL,
  levelKey,
  recommendationReason,
  routeName,
} from './risk'

test('routes are lettered in the order the server lists them', () => {
  const { routes } = makePlan()
  expect(routeName(routes, 'route-1')).toBe('Route A')
  expect(routeName(routes, 'route-3')).toBe('Route C')
})

test('every level has its own name and colour', () => {
  expect(LEVEL_KEYS).toEqual(['low', 'moderate', 'high', 'severe', 'no_travel', 'no_forecast'])
  expect(new Set(LEVEL_KEYS.map((level) => LEVEL_COLOR[level])).size).toBe(LEVEL_KEYS.length)
  expect(new Set(LEVEL_KEYS.map((level) => LEVEL_LABEL[level])).size).toBe(LEVEL_KEYS.length)
})

test('a missing level means there is no forecast', () => {
  expect(levelKey(null)).toBe('no_forecast')
  expect(levelKey('severe')).toBe('severe')
})

function recommendation(decidedBy: Criterion | null): Recommendation {
  return { status: 'recommended', route_id: 'route-1', decided_by: decidedBy, order: ['route-1'] }
}

test.each<[Criterion, RegExp]>([
  ['no_travel', /travel is not advised/],
  ['severe_miles', /fewer Severe miles/],
  ['high_miles', /ties .* on Severe miles and has fewer High miles/],
  ['average_risk', /ties .* on Severe and High miles and has a lower average risk/],
  ['travel_time', /matches .* on weather risk and is faster/],
])('the reason for %s names the rule that decided', (criterion, wording) => {
  expect(recommendationReason(recommendation(criterion), 3)).toMatch(wording)
})

test('a lone route and a full tie get their own reasons', () => {
  expect(recommendationReason(recommendation(null), 1)).toMatch(/only truck route/)
  expect(recommendationReason(recommendation(null), 3)).toMatch(/ties .* on every measure/)
})
