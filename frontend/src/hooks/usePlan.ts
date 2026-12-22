import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, fetchPlan } from '../api/client'
import type { Plan } from '../api/types'
import type { Trip } from '../components/TripForm'

export type PlanState =
  | { status: 'idle' }
  | { status: 'loading'; trip: Trip }
  | { status: 'failed'; trip: Trip; error: ApiError }
  | { status: 'ready'; trip: Trip; plan: Plan }

/** Asks the server for a trip plan; a newer request cancels the one before it. */
export function usePlan(): { state: PlanState; plan: (trip: Trip) => void } {
  const [state, setState] = useState<PlanState>({ status: 'idle' })
  const running = useRef<AbortController | null>(null)

  useEffect(() => () => running.current?.abort(), [])

  const plan = useCallback((trip: Trip) => {
    running.current?.abort()
    const controller = new AbortController()
    running.current = controller
    setState({ status: 'loading', trip })

    fetchPlan(trip.request, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setState({ status: 'ready', trip, plan: result })
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return
        const error =
          reason instanceof ApiError
            ? reason
            : new ApiError(0, 'error', 'Something went wrong. Try again.')
        setState({ status: 'failed', trip, error })
      })
  }, [])

  return { state, plan }
}
