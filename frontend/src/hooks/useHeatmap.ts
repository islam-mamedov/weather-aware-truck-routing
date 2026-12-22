import { useCallback, useEffect, useState } from 'react'
import { ApiError, fetchHeatmap } from '../api/client'
import type { Heatmap, TripRequest } from '../api/types'

export type HeatmapState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'failed'; message: string }
  | { status: 'ready'; heatmap: Heatmap }

type Answer = { trip: TripRequest; attempt: number; state: HeatmapState }

/**
 * Loads the heatmap for a trip once its plan is on screen. Pass null while
 * there is no plan. A change of trip cancels the request in flight.
 */
export function useHeatmap(trip: TripRequest | null): { state: HeatmapState; retry: () => void } {
  const [attempt, setAttempt] = useState(0)
  const [answer, setAnswer] = useState<Answer | null>(null)

  useEffect(() => {
    if (!trip) return
    const controller = new AbortController()
    fetchHeatmap(trip, controller.signal)
      .then((heatmap) => {
        if (!controller.signal.aborted) {
          setAnswer({ trip, attempt, state: { status: 'ready', heatmap } })
        }
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        const message =
          reason instanceof ApiError ? reason.message : 'The weather map could not be loaded.'
        setAnswer({ trip, attempt, state: { status: 'failed', message } })
      })
    return () => controller.abort()
  }, [trip, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])

  // An answer counts only for the trip and attempt it was asked for.
  let state: HeatmapState = { status: 'idle' }
  if (trip) {
    state =
      answer?.trip === trip && answer.attempt === attempt ? answer.state : { status: 'loading' }
  }
  return { state, retry }
}
