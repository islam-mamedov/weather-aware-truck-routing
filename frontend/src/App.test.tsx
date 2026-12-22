import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'
import type { Plan } from './api/types'
import type { HeatField } from './lib/heatField'
import { makeHeatmap, makePlan } from './test/fixtures'

// The real map needs WebGL, which the test browser does not have. This stand-in
// shows what the page tells the map and lets a test act as a click on it.
vi.mock('./components/MapView', () => ({
  default: (props: {
    plan: Plan | null
    selectedRouteId: string | null
    focused: number | null
    heat?: { field: HeatField; hour: number } | null
    truck?: { position: [number, number]; label: string } | null
    onSelectRoute: (routeId: string) => void
    onFocusCheckpoint: (routeId: string, index: number | null) => void
  }) => (
    <div data-testid="map">
      <output data-testid="map-state">
        {JSON.stringify({
          routes: props.plan?.routes.length ?? 0,
          selected: props.selectedRouteId,
          focused: props.focused,
        })}
      </output>
      <output data-testid="map-heat">
        {JSON.stringify({ hour: props.heat?.hour ?? null, truck: props.truck?.label ?? null })}
      </output>
      <button onClick={() => props.onSelectRoute('route-3')}>map: select route-3</button>
      <button onClick={() => props.onFocusCheckpoint('route-1', 1)}>map: checkpoint</button>
    </div>
  ),
}))

type Answer = Response | Error

/**
 * Answers plan requests from the given answers, in order, repeating the last.
 * The weather map is asked for separately and gets its own answer.
 */
function stubFetch(...answers: Answer[]) {
  const queue = [...answers]
  const heatmap = Response.json(makeHeatmap())
  const fetchMock = vi.fn((url: string, _init?: RequestInit) => {
    if (url === '/api/heatmap/') return Promise.resolve(heatmap.clone())
    const answer = queue.length > 1 ? queue.shift()! : queue[0]
    return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer.clone())
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const callsTo = (fetchMock: ReturnType<typeof stubFetch>, url: string) =>
  fetchMock.mock.calls.filter(([called]) => called === url)

async function planExample() {
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Cheyenne to Salt Lake City' }))
}

const mapState = async () =>
  JSON.parse((await screen.findByTestId('map-state')).textContent ?? '{}') as {
    routes: number
    selected: string | null
    focused: number | null
  }

const mapHeat = async () =>
  JSON.parse((await screen.findByTestId('map-heat')).textContent ?? '{}') as {
    hour: number | null
    truck: string | null
  }

const routeCards = () =>
  screen
    .getAllByRole('listitem')
    .filter((item) => item.classList.contains('route-card'))
    .map((card) => within(card))

test('before a trip is planned the page explains itself and the map is empty', async () => {
  stubFetch(Response.json(makePlan()))
  render(<App />)

  expect(screen.getByText(/Enter a trip to see up to three routes/)).toBeInTheDocument()
  expect(await mapState()).toEqual({ routes: 0, selected: null, focused: null })
})

test('planning a trip shows the recommendation and the routes, best first', async () => {
  const fetchMock = stubFetch(Response.json(makePlan()))
  await planExample()

  expect(await screen.findByRole('heading', { name: 'Take Route B' })).toBeInTheDocument()
  expect(fetchMock.mock.calls[0][0]).toBe('/api/plan/')
  expect(screen.getByText('Cheyenne, WY to Salt Lake City, UT')).toBeInTheDocument()
  expect(screen.getByText(/Leaving Wed, Dec 23, 6:00 AM MST with 42,000 lb/)).toBeInTheDocument()

  const cards = routeCards()
  expect(cards.map((card) => card.getByText(/^Route [A-C]$/).textContent)).toEqual([
    'Route B',
    'Route C',
    'Route A',
  ])
  expect(cards[0].getByText('Recommended')).toBeInTheDocument()
  expect(cards[0].getByText('2 h 10 min')).toBeInTheDocument()
  expect(cards[0].getByText('120.0 mi')).toBeInTheDocument()
  expect(cards[1].getByText('#2')).toBeInTheDocument()
  expect(cards[1].getByText(/A detour built by steering around/)).toBeInTheDocument()
  expect(cards[2].getByText('#3')).toBeInTheDocument()
  expect(cards[2].getByRole('img')).toHaveAccessibleName(
    'Miles by risk level: 60.0 mi Low, 40.0 mi Severe',
  )

  // The best route is the one shown on the map and in the table.
  expect(await mapState()).toEqual({ routes: 3, selected: 'route-2', focused: null })
  expect(screen.getByRole('heading', { name: 'Route B checkpoints' })).toBeInTheDocument()
  expect(screen.getAllByRole('row')).toHaveLength(1 + 3)
})

test('choosing another route card switches the map and the table', async () => {
  stubFetch(Response.json(makePlan()))
  await planExample()
  await screen.findByRole('heading', { name: 'Take Route B' })

  const routeA = routeCards()[2]
  fireEvent.click(routeA.getByRole('button', { pressed: false }))

  expect(await mapState()).toMatchObject({ selected: 'route-1' })
  expect(screen.getByRole('heading', { name: 'Route A checkpoints' })).toBeInTheDocument()
  const rows = screen.getAllByRole('row')
  expect(rows).toHaveLength(1 + 2)
  // 38 mph gusts with this load: Severe, and the table says why.
  expect(within(rows[2]).getByText('38')).toBeInTheDocument()
  expect(within(rows[2]).getByText('Severe')).toBeInTheDocument()
  expect(within(rows[2]).getByText('wind, with this load')).toBeInTheDocument()
})

test('a table row and the map point at the same checkpoint', async () => {
  stubFetch(Response.json(makePlan()))
  await planExample()
  await screen.findByRole('heading', { name: 'Take Route B' })

  fireEvent.click(screen.getAllByRole('row')[2])
  expect(await mapState()).toEqual({ routes: 3, selected: 'route-2', focused: 1 })
  expect(screen.getAllByRole('row')[2]).toHaveClass('is-focused')

  // The same row again lets go of it.
  fireEvent.click(screen.getAllByRole('row')[2])
  expect(await mapState()).toMatchObject({ focused: null })

  // A click on another route's checkpoint on the map moves both.
  fireEvent.click(screen.getByRole('button', { name: 'map: checkpoint' }))
  expect(await mapState()).toMatchObject({ selected: 'route-1', focused: 1 })
  expect(screen.getByRole('heading', { name: 'Route A checkpoints' })).toBeInTheDocument()
  expect(screen.getAllByRole('row')[2]).toHaveClass('is-focused')

  // Choosing a route from the map drops the checkpoint.
  fireEvent.click(screen.getByRole('button', { name: 'map: select route-3' }))
  expect(await mapState()).toMatchObject({ selected: 'route-3', focused: null })
})

test('when no route is safe, none is marked as recommended', async () => {
  const plan = makePlan({
    recommendation: {
      status: 'do_not_travel',
      route_id: null,
      decided_by: 'no_travel',
      order: ['route-3', 'route-1', 'route-2'],
    },
  })
  plan.routes[2].risk = { ...plan.routes[2].risk, worst_level: 'no_travel', travel_advised: false }
  stubFetch(Response.json(plan))
  await planExample()

  expect(
    await screen.findByRole('heading', { name: 'Do not travel at this time' }),
  ).toBeInTheDocument()
  expect(screen.queryByText('Recommended')).not.toBeInTheDocument()
  const cards = routeCards()
  expect(cards[0].getByText('#1')).toBeInTheDocument()
  expect(cards[0].getByText('Travel not advised')).toBeInTheDocument()
  expect(cards[1].queryByText('Travel not advised')).not.toBeInTheDocument()
  // The least bad route is still the one shown first.
  expect(await mapState()).toMatchObject({ selected: 'route-3' })
})

test('a checkpoint with no forecast shows dashes, not zeros', async () => {
  const plan = makePlan()
  plan.routes[1].checkpoints[2] = { ...plan.routes[1].checkpoints[2], weather: null, risk: null }
  stubFetch(Response.json(plan))
  await planExample()
  await screen.findByRole('heading', { name: 'Take Route B' })

  const last = within(screen.getAllByRole('row')[3])
  expect(last.getAllByText('–')).toHaveLength(3)
  expect(last.getByText('No forecast')).toBeInTheDocument()
})

test('a service failure is explained and can be retried', async () => {
  const fetchMock = stubFetch(
    Response.json(
      { error: { code: 'weather_unavailable', message: 'The weather service is busy.' } },
      { status: 503 },
    ),
    Response.json(makePlan()),
  )
  await planExample()

  const alert = await screen.findByRole('alert')
  expect(within(alert).getByText('The weather service is busy.')).toBeInTheDocument()
  expect(await mapState()).toMatchObject({ routes: 0 })

  fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('heading', { name: 'Take Route B' })).toBeInTheDocument()
  const plans = callsTo(fetchMock, '/api/plan/')
  expect(plans).toHaveLength(2)
  expect(plans[1][1]?.body).toBe(plans[0][1]?.body)
})

test('a trip with no route is explained without a pointless retry', async () => {
  stubFetch(
    Response.json(
      { error: { code: 'no_route', message: 'No truck route was found.' } },
      { status: 422 },
    ),
  )
  await planExample()

  const alert = await screen.findByRole('alert')
  expect(within(alert).getByText('No truck route was found.')).toBeInTheDocument()
  expect(within(alert).queryByRole('button')).not.toBeInTheDocument()
})

test('a lost connection is reported', async () => {
  stubFetch(new TypeError('Failed to fetch'))
  await planExample()

  expect(await screen.findByText(/could not be reached/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})

test("the server's complaint about a field appears in the form", async () => {
  stubFetch(
    Response.json(
      {
        error: {
          code: 'invalid_request',
          message: 'Some details in the request are not valid.',
          fields: { departure: ['Departure is too far ahead.'] },
        },
      },
      { status: 400 },
    ),
  )
  await planExample()

  expect(await screen.findByText('Departure is too far ahead.')).toBeInTheDocument()
})

test('the weather map is asked for once the plan is in, for the same trip', async () => {
  const fetchMock = stubFetch(Response.json(makePlan()))
  await planExample()
  await screen.findByRole('heading', { name: 'Take Route B' })

  const slider = await screen.findByRole('slider', { name: 'Hours after departure' })
  await waitFor(async () => expect(await mapHeat()).toEqual({ hour: 0, truck: 'Truck' }))

  const [plan] = callsTo(fetchMock, '/api/plan/')
  const [heatmap, ...more] = callsTo(fetchMock, '/api/heatmap/')
  expect(more).toHaveLength(0)
  const { interval_miles: _, ...trip } = JSON.parse(String(plan[1]?.body))
  expect(JSON.parse(String(heatmap[1]?.body))).toEqual(trip)

  // Moving the slider repaints the map for that hour without asking the server again.
  fireEvent.change(slider, { target: { value: '1' } })
  // In this made-up plan every checkpoint is reached at once, so the truck has arrived.
  expect(await mapHeat()).toEqual({ hour: 1, truck: null })
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

test('no weather map is asked for when the plan fails', async () => {
  const fetchMock = stubFetch(
    Response.json({ error: { code: 'no_route', message: 'No truck route.' } }, { status: 422 }),
  )
  await planExample()
  await screen.findByRole('alert')

  expect(callsTo(fetchMock, '/api/heatmap/')).toHaveLength(0)
  expect(screen.queryByRole('slider')).not.toBeInTheDocument()
})

test('a trip too long for the chosen spacing says which spacing was used', async () => {
  stubFetch(Response.json(makePlan({ interval_miles: 25, interval_widened_from: 10 })))
  await planExample()

  expect(await screen.findByRole('note')).toHaveTextContent(
    'This trip is too long to check every 10 miles, so the weather was checked every 25 miles.',
  )
})

test('a plan at the spacing asked for carries no such note', async () => {
  stubFetch(Response.json(makePlan()))
  await planExample()
  await screen.findByRole('heading', { name: 'Take Route B' })

  expect(screen.queryByRole('note')).not.toBeInTheDocument()
})
