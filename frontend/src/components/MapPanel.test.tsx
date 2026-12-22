import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Heatmap, Plan, TripRequest } from '../api/types'
import type { HeatField } from '../lib/heatField'
import { makeCheckpoint, makeHeatmap, makePlan, makeRoute } from '../test/fixtures'
import { MapPanel, PLAY_STEP_MS } from './MapPanel'

// The real map needs WebGL; this stand-in shows what the panel hands to it.
vi.mock('./MapView', () => ({
  default: (props: {
    heat?: { field: HeatField; hour: number } | null
    truck?: { position: [number, number]; label: string } | null
  }) => (
    <output data-testid="map">
      {JSON.stringify({
        hour: props.heat?.hour ?? null,
        size: props.heat ? [props.heat.field.width, props.heat.field.height] : null,
        truck: props.truck ?? null,
      })}
    </output>
  ),
}))

afterEach(() => vi.useRealTimers())

const TRIP: TripRequest = {
  origin: { lat: 40, lon: -105 },
  destination: { lat: 41, lon: -105 },
  departure: '2026-12-23T13:00:00.000Z',
  load_lb: 42000,
}

/** One route: mile 0 at 13:00 and mile 100 at 15:00, straight north. */
function shortPlan(): Plan {
  return makePlan({
    routes: [
      makeRoute('route-1', {
        distance_miles: 100,
        checkpoints: [
          makeCheckpoint(0, 'low', { eta: '2026-12-23T13:00:00Z' }),
          makeCheckpoint(100, 'low', { eta: '2026-12-23T15:00:00Z' }),
        ],
        stretches: [
          {
            from_mile: 0,
            to_mile: 100,
            level: 'low',
            path: [
              [-105, 40],
              [-105, 41],
            ],
          },
        ],
      }),
    ],
  })
}

function stubHeatmap(answer: Heatmap | Response = makeHeatmap()) {
  const response = answer instanceof Response ? answer : Response.json(answer)
  const fetchMock = vi.fn((_url: string, _init?: RequestInit) => Promise.resolve(response.clone()))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function show(plan: Plan | null = shortPlan(), trip: TripRequest | null = TRIP) {
  const view = render(
    <MapPanel
      plan={plan}
      trip={trip}
      busy={false}
      selectedRouteId="route-1"
      focused={null}
      onSelectRoute={() => {}}
      onFocusCheckpoint={() => {}}
    />,
  )
  // Let the lazily loaded map and the heatmap request settle.
  await act(async () => {
    await vi.dynamicImportSettled()
  })
  await screen.findByTestId('map')
  return view
}

const map = () =>
  JSON.parse(screen.getByTestId('map').textContent ?? '{}') as {
    hour: number | null
    size: number[] | null
    truck: { position: [number, number]; label: string; mile: number } | null
  }
const slider = () => screen.getByRole('slider', { name: 'Hours after departure' })

test('without a plan there is no slider and nothing is asked for', async () => {
  const fetchMock = stubHeatmap()
  await show(null, null)

  expect(screen.queryByRole('slider')).not.toBeInTheDocument()
  expect(fetchMock).not.toHaveBeenCalled()
  expect(map()).toEqual({ hour: null, size: null, truck: null })
})

test('a plan loads its heatmap and starts at the departure hour, truck at the origin', async () => {
  const fetchMock = stubHeatmap()
  await show()

  expect(fetchMock).toHaveBeenCalledTimes(1)
  expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual(TRIP)
  expect(slider()).toHaveValue('0')
  expect(map()).toEqual({
    hour: 0,
    size: [24, 32],
    truck: { position: [-105, 40], mile: 0, label: 'Truck' },
  })
  expect(screen.getByText(/Route A: the truck is at mile 0 of 100\./)).toBeInTheDocument()
})

test('moving the slider moves the heatmap and the truck together, with no new request', async () => {
  const fetchMock = stubHeatmap()
  await show()

  fireEvent.change(slider(), { target: { value: '1' } })

  expect(map().hour).toBe(1)
  expect(map().truck).toEqual({ position: [-105, 40.5], mile: 50, label: 'Truck +1 h' })
  expect(screen.getByText(/the truck is at mile 50 of 100\./)).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

test('after arrival the truck leaves the map and the note says so', async () => {
  stubHeatmap()
  await show()

  fireEvent.change(slider(), { target: { value: '3' } })

  expect(map().hour).toBe(3)
  expect(map().truck).toBeNull()
  expect(screen.getByText(/Route A: the truck has arrived\./)).toBeInTheDocument()
})

test('switching the shading off hides the heatmap but keeps the truck', async () => {
  stubHeatmap()
  await show()

  fireEvent.click(screen.getByRole('checkbox', { name: 'Weather shading' }))
  expect(map().hour).toBeNull()
  expect(map().truck).not.toBeNull()

  fireEvent.click(screen.getByRole('checkbox', { name: 'Weather shading' }))
  expect(map().hour).toBe(0)
})

test('playing steps an hour at a time, wraps after the last hour, and pauses', async () => {
  stubHeatmap(makeHeatmap({ hours: 2, cells: [{ lat: 40, lon: -105, scores: [0, 1, 2] }] }))
  await show()
  vi.useFakeTimers()

  fireEvent.click(screen.getByRole('button', { name: 'Play the forecast hour by hour' }))
  expect(slider()).toHaveValue('0')

  const hours = []
  for (let step = 0; step < 4; step++) {
    act(() => void vi.advanceTimersByTime(PLAY_STEP_MS))
    hours.push(map().hour)
  }
  expect(hours).toEqual([1, 2, 0, 1])

  fireEvent.click(screen.getByRole('button', { name: 'Pause the forecast' }))
  act(() => void vi.advanceTimersByTime(PLAY_STEP_MS * 3))
  expect(map().hour).toBe(1)
})

test('dragging the slider while it plays stops the playing', async () => {
  stubHeatmap()
  await show()
  vi.useFakeTimers()
  fireEvent.click(screen.getByRole('button', { name: 'Play the forecast hour by hour' }))

  fireEvent.change(slider(), { target: { value: '20' } })
  act(() => void vi.advanceTimersByTime(PLAY_STEP_MS * 3))

  expect(map().hour).toBe(20)
  expect(screen.getByRole('button', { name: 'Play the forecast hour by hour' })).toBeInTheDocument()
})

test('a new plan starts again at the departure hour', async () => {
  stubHeatmap()
  const view = await show()
  fireEvent.change(slider(), { target: { value: '30' } })

  await act(async () => {
    view.rerender(
      <MapPanel
        plan={shortPlan()}
        trip={{ ...TRIP }}
        busy={false}
        selectedRouteId="route-1"
        focused={null}
        onSelectRoute={() => {}}
        onFocusCheckpoint={() => {}}
      />,
    )
  })

  expect(slider()).toHaveValue('0')
})

test('when the heatmap fails the routes and slider still work, and it can be retried', async () => {
  const fetchMock = stubHeatmap(
    Response.json(
      { error: { code: 'weather_unavailable', message: 'The weather service is busy.' } },
      { status: 503 },
    ),
  )
  await show()

  expect(await screen.findByRole('alert')).toHaveTextContent('The weather service is busy.')
  expect(map().hour).toBeNull()
  fireEvent.change(slider(), { target: { value: '1' } })
  expect(map().truck?.mile).toBe(50)

  fetchMock.mockImplementation(() => Promise.resolve(Response.json(makeHeatmap())))
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  })

  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(map().hour).toBe(1)
})

test('the planning notice shows while a trip is being planned', async () => {
  stubHeatmap()
  render(
    <MapPanel
      plan={null}
      trip={null}
      busy
      selectedRouteId={null}
      focused={null}
      onSelectRoute={() => {}}
      onFocusCheckpoint={() => {}}
    />,
  )

  expect(await screen.findByText(/Planning the trip/)).toBeInTheDocument()
})
