import { expect, test, vi } from 'vitest'
import { makeHeatmap, makePlan } from '../test/fixtures'
import { ApiError, fetchHeatmap, fetchPlan, searchPlaces } from './client'
import type { PlanRequest } from './types'

const TRIP: PlanRequest = {
  origin: { lat: 41.14, lon: -104.82 },
  destination: { lat: 40.76, lon: -111.89 },
  departure: '2026-12-23T13:00:00.000Z',
  load_lb: 42000,
}

function stubFetch(answer: Response | Error) {
  const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
    answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

test('a plan is requested with the trip as JSON', async () => {
  const plan = makePlan()
  const fetchMock = stubFetch(Response.json(plan))

  await expect(fetchPlan(TRIP)).resolves.toEqual(plan)

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/plan/')
  expect(init?.method).toBe('POST')
  expect(JSON.parse(String(init?.body))).toEqual(TRIP)
  expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json' })
})

test('a heatmap is requested for the trip alone, without the checkpoint spacing', async () => {
  const heatmap = makeHeatmap()
  const fetchMock = stubFetch(Response.json(heatmap))
  const controller = new AbortController()

  await expect(
    fetchHeatmap({ ...TRIP, interval_miles: 25 } as PlanRequest, controller.signal),
  ).resolves.toEqual(heatmap)

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/heatmap/')
  expect(init?.method).toBe('POST')
  expect(init?.signal).toBe(controller.signal)
  expect(JSON.parse(String(init?.body))).toEqual(TRIP)
})

test('a place search sends the text safely encoded', async () => {
  const places = [{ label: 'Coeur d’Alene, ID', lat: 47.68, lon: -116.78 }]
  const fetchMock = stubFetch(Response.json({ places }))

  await expect(searchPlaces('coeur d&alene?')).resolves.toEqual(places)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/places/?q=coeur+d%26alene%3F')
})

test("the server's own message and field problems reach the caller", async () => {
  stubFetch(
    Response.json(
      {
        error: {
          code: 'invalid_request',
          message: 'Some details in the request are not valid.',
          fields: { load_lb: ['Ensure this value is less than or equal to 100000.'] },
        },
      },
      { status: 400 },
    ),
  )

  const error = await fetchPlan(TRIP).catch((reason: unknown) => reason)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({
    status: 400,
    code: 'invalid_request',
    message: 'Some details in the request are not valid.',
    fields: { load_lb: ['Ensure this value is less than or equal to 100000.'] },
  })
})

test('an error page that is not from the API gets a plain message', async () => {
  stubFetch(new Response('<html>Bad Gateway</html>', { status: 502 }))

  const error = await fetchPlan(TRIP).catch((reason: unknown) => reason)

  expect(error).toMatchObject({ status: 502, code: 'error', fields: {} })
  expect((error as ApiError).message).toMatch(/could not be reached/)
})

test('a network failure is reported, not thrown raw', async () => {
  stubFetch(new TypeError('Failed to fetch'))

  const error = await fetchPlan(TRIP).catch((reason: unknown) => reason)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 0, code: 'network' })
})

test('a cancelled request stays recognisable as cancelled', async () => {
  const aborted = Object.assign(new Error('The operation was aborted.'), { name: 'AbortError' })
  stubFetch(aborted)

  const error = await fetchPlan(TRIP).catch((reason: unknown) => reason)

  expect(error).toBe(aborted)
})
