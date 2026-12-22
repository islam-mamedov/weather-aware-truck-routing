import { act, renderHook } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Trip } from '../components/TripForm'
import { makePlan } from '../test/fixtures'
import { usePlan } from './usePlan'

function trip(name: string): Trip {
  const place = { label: name, lat: 40, lon: -105 }
  return {
    from: place,
    to: place,
    request: {
      origin: { lat: 40, lon: -105 },
      destination: { lat: 41, lon: -106 },
      departure: '2026-12-23T13:00:00.000Z',
      load_lb: 40000,
    },
  }
}

/** A fetch whose answers arrive only when the test says so. */
function stubSlowFetch() {
  const pending: { signal: AbortSignal; answer: (response: Response) => void }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(
      (_url: string, init?: RequestInit) =>
        new Promise<Response>((resolve) => {
          pending.push({ signal: init!.signal!, answer: resolve })
        }),
    ),
  )
  return pending
}

test('a newer request cancels the older one, whose late answer is ignored', async () => {
  const pending = stubSlowFetch()
  const { result } = renderHook(() => usePlan())
  const first = trip('first')
  const second = trip('second')

  act(() => result.current.plan(first))
  act(() => result.current.plan(second))

  expect(pending[0].signal.aborted).toBe(true)
  expect(pending[1].signal.aborted).toBe(false)

  const newer = makePlan({ load_lb: 2 })
  await act(async () => pending[1].answer(Response.json(newer)))
  await act(async () => pending[0].answer(Response.json(makePlan({ load_lb: 1 }))))

  expect(result.current.state).toEqual({ status: 'ready', trip: second, plan: newer })
})

test('leaving the page cancels the request in flight', () => {
  const pending = stubSlowFetch()
  const { result, unmount } = renderHook(() => usePlan())
  act(() => result.current.plan(trip('only')))

  unmount()

  expect(pending[0].signal.aborted).toBe(true)
})
