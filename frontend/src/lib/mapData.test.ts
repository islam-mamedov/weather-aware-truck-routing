import { expect, test } from 'vitest'
import { makeCheckpoint, makePlan, makeRoute } from '../test/fixtures'
import { checkpointFeatures, labelAnchor, planBounds, stretchFeatures } from './mapData'

test('every stretch becomes a line tagged with its route and level', () => {
  const plan = makePlan()
  const lines = stretchFeatures(plan).features

  expect(lines).toHaveLength(2 + 3 + 2)
  expect(lines[1].properties).toEqual({ routeId: 'route-1', level: 'severe' })
  expect(lines[1].geometry.coordinates).toEqual(plan.routes[0].stretches[1].path)
})

test('a stretch with no forecast is tagged so, and one too short to draw is left out', () => {
  const route = makeRoute('route-1', { checkpoints: [makeCheckpoint(0, null), makeCheckpoint(25)] })
  route.stretches[1].path = [[-105, 40]]
  const lines = stretchFeatures(makePlan({ routes: [route] })).features

  expect(lines.map((line) => line.properties.level)).toEqual(['no_forecast'])
})

test('checkpoints become points that remember their place on the route', () => {
  const plan = makePlan()
  const points = checkpointFeatures(plan).features

  expect(points).toHaveLength(2 + 3 + 2)
  expect(points[3].properties).toEqual({ routeId: 'route-2', index: 1, level: 'moderate' })
  // Longitude first, as map libraries expect.
  expect(points[3].geometry.coordinates).toEqual([-105, 40.25])
})

test('the bounds hold every point of every route', () => {
  const west = makeRoute('route-1')
  west.stretches = [
    {
      from_mile: 0,
      to_mile: 10,
      level: 'low',
      path: [
        [-112, 40.5],
        [-110, 41.5],
      ],
    },
  ]
  const east = makeRoute('route-2')
  east.stretches = [
    {
      from_mile: 0,
      to_mile: 10,
      level: 'low',
      path: [
        [-104, 39],
        [-106, 40],
      ],
    },
  ]

  expect(planBounds(makePlan({ routes: [west, east] }))).toEqual([-112, 39, -104, 41.5])
})

test('a route is named where it is furthest from the other routes', () => {
  const shared: [number, number][] = [
    [-105, 40],
    [-105, 40.1],
  ]
  const north = makeRoute('route-1')
  north.stretches = [
    { from_mile: 0, to_mile: 10, level: 'low', path: [...shared, [-105, 40.6], [-105, 41]] },
  ]
  const south = makeRoute('route-2')
  south.stretches = [
    { from_mile: 0, to_mile: 10, level: 'low', path: [...shared, [-105, 39.5], [-105, 39]] },
  ]

  expect(labelAnchor(north, [south])).toEqual([-105, 41])
  expect(labelAnchor(south, [north])).toEqual([-105, 39])
})

test('a lone route is named at its middle, and a route with no line is not named', () => {
  const route = makeRoute('route-1')
  route.stretches = [
    {
      from_mile: 0,
      to_mile: 10,
      level: 'low',
      path: [
        [-105, 40],
        [-105, 40.5],
        [-105, 41],
      ],
    },
  ]
  expect(labelAnchor(route, [])).toEqual([-105, 40.5])

  route.stretches = []
  expect(labelAnchor(route, [])).toBeNull()
})
