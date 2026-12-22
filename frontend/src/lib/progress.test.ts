import { expect, test } from 'vitest'
import { makeCheckpoint, makeRoute } from '../test/fixtures'
import { truckAt } from './progress'

const at = (clock: string) => Date.parse(`2026-12-23T${clock}:00Z`)

/** Fifty miles north along one meridian: mile 0 at 13:00, mile 25 at 13:30, mile 50 at 14:30. */
const ROUTE = makeRoute('route-1', {
  distance_miles: 50,
  checkpoints: [
    makeCheckpoint(0, 'low', { eta: '2026-12-23T13:00:00Z' }),
    makeCheckpoint(25, 'low', { eta: '2026-12-23T13:30:00Z' }),
    makeCheckpoint(50, 'low', { eta: '2026-12-23T14:30:00Z' }),
  ],
  // Each checkpoint stands for the road halfway to its neighbours.
  stretches: [
    {
      from_mile: 0,
      to_mile: 12.5,
      level: 'low',
      path: [
        [-105, 40],
        [-105, 40.125],
      ],
    },
    {
      from_mile: 12.5,
      to_mile: 37.5,
      level: 'low',
      path: [
        [-105, 40.125],
        [-105, 40.375],
      ],
    },
    {
      from_mile: 37.5,
      to_mile: 50,
      level: 'low',
      path: [
        [-105, 40.375],
        [-105, 40.5],
      ],
    },
  ],
})

test('the truck starts at the origin and ends at the destination', () => {
  expect(truckAt(ROUTE, at('13:00'))).toEqual({ position: [-105, 40], mile: 0 })
  expect(truckAt(ROUTE, at('14:30'))).toEqual({ position: [-105, 40.5], mile: 50 })
})

test('between checkpoints the truck is placed by the time driven', () => {
  // A third of the way through the first half hour.
  const early = truckAt(ROUTE, at('13:10'))!
  expect(early.mile).toBeCloseTo(25 / 3)
  expect(early.position[1]).toBeCloseTo(40 + 25 / 3 / 100)

  // The second leg is slower: 25 miles in an hour.
  const late = truckAt(ROUTE, at('14:00'))!
  expect(late.mile).toBeCloseTo(37.5)
  expect(late.position[1]).toBeCloseTo(40.375)
  expect(late.position[0]).toBe(-105)

  // Mile 31.25 is three quarters of the way along the middle piece of road.
  const middle = truckAt(ROUTE, at('13:45'))!
  expect(middle.mile).toBeCloseTo(31.25)
  expect(middle.position[1]).toBeCloseTo(40.3125)
})

test('there is no truck on the road before departure or after arrival', () => {
  expect(truckAt(ROUTE, at('12:59'))).toBeNull()
  expect(truckAt(ROUTE, at('14:31'))).toBeNull()
})

test('the truck follows the bends of the road, by distance', () => {
  const bent = makeRoute('route-1', {
    checkpoints: [
      makeCheckpoint(0, 'low', { eta: '2026-12-23T13:00:00Z' }),
      makeCheckpoint(40, 'low', { eta: '2026-12-23T14:00:00Z' }),
    ],
    stretches: [
      {
        from_mile: 0,
        to_mile: 40,
        level: 'low',
        // Three units north on the equator, then one unit east.
        path: [
          [0, 0],
          [0, 0.3],
          [0.1, 0.3],
        ],
      },
    ],
  })

  // Halfway in time is mile 20: two thirds of the way up the first leg.
  const beforeBend = truckAt(bent, at('13:30'))!.position
  expect(beforeBend[0]).toBe(0)
  expect(beforeBend[1]).toBeCloseTo(0.2)
  // Mile 36 is past the corner at mile 30, six tenths of the way along the second leg.
  const afterBend = truckAt(bent, at('13:54'))!.position
  expect(afterBend[1]).toBeCloseTo(0.3)
  expect(afterBend[0]).toBeCloseTo(0.06)
})

test('away from the equator a degree east counts for less road than a degree north', () => {
  const route = makeRoute('route-1', {
    checkpoints: [
      makeCheckpoint(0, 'low', { eta: '2026-12-23T13:00:00Z' }),
      makeCheckpoint(40, 'low', { eta: '2026-12-23T14:00:00Z' }),
    ],
    stretches: [
      {
        from_mile: 0,
        to_mile: 40,
        level: 'low',
        // At 60 north, a degree of longitude is half as long as a degree of latitude.
        path: [
          [0, 60],
          [1, 60],
          [1, 60.5],
        ],
      },
    ],
  })

  // Both legs are the same length on the ground, so halfway is the corner.
  const halfway = truckAt(route, at('13:30'))!.position
  expect(halfway[0]).toBeCloseTo(1, 5)
  expect(halfway[1]).toBeCloseTo(60, 5)
})

test('a route with no checkpoints or no road has no truck', () => {
  expect(truckAt(makeRoute('route-1', { checkpoints: [], stretches: [] }), at('13:00'))).toBeNull()
  expect(truckAt({ ...ROUTE, stretches: [] }, at('13:10'))).toBeNull()
})
