import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { TripRequest } from '../api/types'
import { makeHeatmap } from '../test/fixtures'
import { useHeatmap } from './useHeatmap'

const trip = (load_lb: number): TripRequest => ({
  origin: { lat: 40, lon: -105 },
  destination: { lat: 41, lon: -106 },
  departure: '2026-12-23T13:00:00.000Z',
  load_lb,
})

/** A fetch whose answers arrive only when the test says so. */
function stubSlowFetch() {
  const pending: { signal: AbortSignal; answer: (response: Response) => void }[] = []
  const fetchMock = vi.fn(
    (_url: string, init?: RequestInit) =>
      new Promise<Response>((resolve) => {
        pending.push({ signal: init!.signal!, answer: resolve })
      }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return { pending, fetchMock }
}

test('nothing is asked for while there is no trip', () => {
  const { fetchMock } = stubSlowFetch()
  const { result } = renderHook(() => useHeatmap(null))

  expect(result.current.state).toEqual({ status: 'idle' })
  expect(fetchMock).not.toHaveBeenCalled()
})

test('a trip loads its heatmap once', async () => {
  const { pending, fetchMock } = stubSlowFetch()
  const first = trip(40000)
  const { result, rerender } = renderHook(() => useHeatmap(first))

  expect(result.current.state).toEqual({ status: 'loading' })
  const heatmap = makeHeatmap()
  await act(async () => pending[0].answer(Response.json(heatmap)))

  expect(result.current.state).toEqual({ status: 'ready', heatmap })
  rerender()
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

test('a new trip cancels the old request, whose late answer is ignored', async () => {
  const { pending } = stubSlowFetch()
  const first = trip(40000)
  const second = trip(20000)
  const { result, rerender } = renderHook(({ request }) => useHeatmap(request), {
    initialProps: { request: first },
  })

  rerender({ request: second })
  expect(pending).toHaveLength(2)
  expect(pending[0].signal.aborted).toBe(true)
  expect(pending[1].signal.aborted).toBe(false)

  await act(async () => pending[0].answer(Response.json(makeHeatmap({ load_lb: 40000 }))))
  expect(result.current.state).toEqual({ status: 'loading' })

  const heatmap = makeHeatmap({ load_lb: 20000 })
  await act(async () => pending[1].answer(Response.json(heatmap)))
  expect(result.current.state).toEqual({ status: 'ready', heatmap })
})

test('the old heatmap is not shown for a new trip while the new one loads', async () => {
  const { pending } = stubSlowFetch()
  const { result, rerender } = renderHook(({ request }) => useHeatmap(request), {
    initialProps: { request: trip(40000) as TripRequest | null },
  })
  await act(async () => pending[0].answer(Response.json(makeHeatmap())))
  expect(result.current.state.status).toBe('ready')

  rerender({ request: trip(20000) })
  expect(result.current.state).toEqual({ status: 'loading' })

  rerender({ request: null })
  expect(result.current.state).toEqual({ status: 'idle' })
  expect(pending[1].signal.aborted).toBe(true)
})

test("a failure carries the server's message and can be retried", async () => {
  const { pending, fetchMock } = stubSlowFetch()
  const first = trip(40000)
  const { result } = renderHook(() => useHeatmap(first))

  await act(async () =>
    pending[0].answer(
      Response.json(
        { error: { code: 'weather_unavailable', message: 'The weather service is busy.' } },
        { status: 503 },
      ),
    ),
  )
  expect(result.current.state).toEqual({
    status: 'failed',
    message: 'The weather service is busy.',
  })

  act(() => result.current.retry())
  expect(result.current.state).toEqual({ status: 'loading' })
  expect(fetchMock).toHaveBeenCalledTimes(2)

  const heatmap = makeHeatmap()
  await act(async () => pending[1].answer(Response.json(heatmap)))
  await waitFor(() => expect(result.current.state).toEqual({ status: 'ready', heatmap }))
})

test('the request is cancelled when the page goes away', () => {
  const { pending } = stubSlowFetch()
  const first = trip(40000)
  const { unmount } = renderHook(() => useHeatmap(first))

  unmount()

  expect(pending[0].signal.aborted).toBe(true)
})
