import type { Heatmap, Place, Plan, PlanRequest, TripRequest } from './types'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api'

/** Field name to messages; nested for the origin and destination points. */
export type FieldErrors = { [field: string]: string[] | FieldErrors }

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: FieldErrors

  constructor(status: number, code: string, message: string, fields: FieldErrors = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

const FALLBACK_MESSAGE = 'The server could not be reached. Check your connection and try again.'

/** Turns a failed response into an ApiError, using the server's message when it sent one. */
async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as {
      error?: { code?: unknown; message?: unknown; fields?: unknown }
    }
    const error = body.error
    if (error && typeof error.message === 'string') {
      const code = typeof error.code === 'string' ? error.code : 'error'
      const fields = (error.fields ?? {}) as FieldErrors
      return new ApiError(response.status, code, error.message, fields)
    }
  } catch {
    // Not JSON: a proxy or the host answered instead of the API.
  }
  return new ApiError(response.status, 'error', FALLBACK_MESSAGE)
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
    })
  } catch (error) {
    // Let a cancelled request stay recognisable as one.
    if ((error as { name?: unknown } | null)?.name === 'AbortError') throw error
    throw new ApiError(0, 'network', FALLBACK_MESSAGE)
  }
  if (!response.ok) throw await toApiError(response)
  return (await response.json()) as T
}

export type Health = { status: 'ok' }

export function fetchHealth(signal?: AbortSignal): Promise<Health> {
  return request<Health>('/health/', { signal })
}

export async function searchPlaces(text: string, signal?: AbortSignal): Promise<Place[]> {
  const query = new URLSearchParams({ q: text })
  const body = await request<{ places: Place[] }>(`/places/?${query}`, { signal })
  return body.places
}

export function fetchPlan(trip: PlanRequest, signal?: AbortSignal): Promise<Plan> {
  return request<Plan>('/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(trip),
    signal,
  })
}

export function fetchHeatmap(trip: TripRequest, signal?: AbortSignal): Promise<Heatmap> {
  const { origin, destination, departure, load_lb } = trip
  return request<Heatmap>('/heatmap/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ origin, destination, departure, load_lb }),
    signal,
  })
}
