import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { makePlan, makeRoute, riskWith } from '../test/fixtures'
import { RecommendationBanner } from './Recommendation'

test('the recommended route is named with the reason it won', () => {
  render(<RecommendationBanner plan={makePlan()} />)

  expect(screen.getByRole('heading', { name: 'Take Route B' })).toBeInTheDocument()
  expect(screen.getByText(/fewer Severe miles/)).toBeInTheDocument()
  // Route B has only Low and Moderate miles, so there is nothing to warn about.
  expect(screen.queryByText(/It still has/)).not.toBeInTheDocument()
})

test('a recommended route that is still rough says how rough', () => {
  const plan = makePlan({
    routes: [
      makeRoute('route-1', { risk: riskWith('severe', { low: 50, high: 20, severe: 30 }) }),
      makeRoute('route-2', { risk: riskWith('high', { low: 60, high: 40 }) }),
    ],
    recommendation: {
      status: 'recommended',
      route_id: 'route-1',
      decided_by: 'travel_time',
      order: ['route-1', 'route-2'],
    },
  })
  const { rerender } = render(<RecommendationBanner plan={plan} />)
  expect(screen.getByText('It still has 30.0 mi of Severe conditions.')).toBeInTheDocument()

  plan.recommendation.route_id = 'route-2'
  rerender(<RecommendationBanner plan={{ ...plan }} />)
  expect(screen.getByText('It still has 40.0 mi of High conditions.')).toBeInTheDocument()
})

test('when every route is unsafe the driver is told not to go', () => {
  const plan = makePlan({
    recommendation: {
      status: 'do_not_travel',
      route_id: null,
      decided_by: 'no_travel',
      order: ['route-3', 'route-1', 'route-2'],
    },
  })
  render(<RecommendationBanner plan={plan} />)

  expect(screen.getByRole('heading', { name: 'Do not travel at this time' })).toBeInTheDocument()
  expect(screen.getByText(/Route C has the least of it/)).toBeInTheDocument()
  expect(screen.queryByText(/^Take /)).not.toBeInTheDocument()
})

test('with no forecast there is no recommendation', () => {
  const plan = makePlan({
    recommendation: {
      status: 'no_forecast',
      route_id: null,
      decided_by: null,
      order: ['route-1', 'route-2', 'route-3'],
    },
  })
  render(<RecommendationBanner plan={plan} />)

  expect(screen.getByRole('heading', { name: 'No recommendation' })).toBeInTheDocument()
  expect(screen.getByText(/no forecast yet/)).toBeInTheDocument()
})
