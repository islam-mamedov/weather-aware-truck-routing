import { act, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Place } from '../api/types'
import { PlaceInput } from './PlaceInput'

const DENVER: Place = { label: 'Denver, CO', lat: 39.74, lon: -104.98 }
const DENVILLE: Place = { label: 'Denville, NJ', lat: 40.89, lon: -74.48 }

let fetchMock: ReturnType<typeof stubPlaces>

function stubPlaces(places: Place[] | Error) {
  const mock = vi.fn((_url: string, _init?: RequestInit) =>
    places instanceof Error ? Promise.reject(places) : Promise.resolve(Response.json({ places })),
  )
  vi.stubGlobal('fetch', mock)
  return mock
}

function Harness({ onChange }: { onChange: (place: Place | null) => void }) {
  const [place, setPlace] = useState<Place | null>(null)
  return (
    <PlaceInput
      label="From"
      value={place}
      onChange={(next) => {
        setPlace(next)
        onChange(next)
      }}
    />
  )
}

function setup() {
  const onChange = vi.fn()
  render(<Harness onChange={onChange} />)
  return { onChange, input: screen.getByRole('combobox', { name: 'From' }) as HTMLInputElement }
}

/** Types into the box and lets the search delay and the answer play out. */
async function type(input: HTMLInputElement, text: string) {
  fireEvent.change(input, { target: { value: text } })
  await act(() => vi.advanceTimersByTimeAsync(300))
}

beforeEach(() => {
  vi.useFakeTimers()
  fetchMock = stubPlaces([DENVER, DENVILLE])
})

afterEach(() => {
  vi.useRealTimers()
})

test('typing suggests places, and clicking one picks it', async () => {
  const { input, onChange } = setup()

  await type(input, 'denv')

  expect(fetchMock).toHaveBeenCalledTimes(1)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/places/?q=denv')
  expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
    'Denver, CO',
    'Denville, NJ',
  ])

  fireEvent.click(screen.getByRole('option', { name: 'Denville, NJ' }))

  expect(onChange).toHaveBeenLastCalledWith(DENVILLE)
  expect(input.value).toBe('Denville, NJ')
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
})

test('one search is sent for a burst of typing, and none for a single letter', async () => {
  const { input } = setup()

  fireEvent.change(input, { target: { value: 'd' } })
  await act(() => vi.advanceTimersByTimeAsync(300))
  expect(fetchMock).not.toHaveBeenCalled()

  fireEvent.change(input, { target: { value: 'de' } })
  await act(() => vi.advanceTimersByTimeAsync(100))
  fireEvent.change(input, { target: { value: 'den' } })
  await act(() => vi.advanceTimersByTimeAsync(300))

  expect(fetchMock).toHaveBeenCalledTimes(1)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/places/?q=den')
})

test('the arrow keys and Enter pick a suggestion', async () => {
  const { input, onChange } = setup()
  await type(input, 'denv')

  expect(screen.getByRole('option', { name: 'Denver, CO' })).toHaveAttribute(
    'aria-selected',
    'true',
  )
  fireEvent.keyDown(input, { key: 'ArrowDown' })
  expect(input).toHaveAttribute(
    'aria-activedescendant',
    screen.getByRole('option', { name: 'Denville, NJ' }).id,
  )
  fireEvent.keyDown(input, { key: 'ArrowDown' })
  fireEvent.keyDown(input, { key: 'ArrowUp' })
  fireEvent.keyDown(input, { key: 'Enter' })

  expect(onChange).toHaveBeenLastCalledWith(DENVILLE)
})

test('editing the text after a pick clears the choice', async () => {
  const { input, onChange } = setup()
  await type(input, 'denv')
  fireEvent.click(screen.getByRole('option', { name: 'Denver, CO' }))

  await type(input, 'Denver, C')

  expect(onChange).toHaveBeenLastCalledWith(null)
  expect(screen.getByRole('listbox')).toBeInTheDocument()
})

test('Escape closes the list', async () => {
  const { input } = setup()
  await type(input, 'denv')

  fireEvent.keyDown(input, { key: 'Escape' })

  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
})

test('no match and a failed search each say so', async () => {
  fetchMock = stubPlaces([])
  const { input } = setup()
  await type(input, 'zzzz')
  expect(screen.getByText(/No places found/)).toBeInTheDocument()

  stubPlaces(new TypeError('Failed to fetch'))
  await type(input, 'zzzzz')
  expect(screen.getByText(/could not be reached/)).toBeInTheDocument()
})

test('an error is tied to the box for screen readers', () => {
  render(<PlaceInput label="To" value={null} onChange={() => {}} error="Pick a destination." />)

  const input = screen.getByRole('combobox', { name: 'To' })
  expect(input).toHaveAttribute('aria-invalid', 'true')
  expect(input).toHaveAccessibleDescription('Pick a destination.')
})

test('Enter does not pick a suggestion that was for an earlier text', async () => {
  const { input, onChange } = setup()
  await type(input, 'denv')

  // Typed on and pressed Enter before the new search could answer.
  fireEvent.change(input, { target: { value: 'dallas' } })
  fireEvent.keyDown(input, { key: 'Enter' })

  expect(onChange).not.toHaveBeenCalled()
  expect(input.value).toBe('dallas')
  expect(screen.getByRole('listbox')).toHaveAttribute('aria-busy', 'true')

  await act(() => vi.advanceTimersByTimeAsync(300))
  expect(screen.getByRole('listbox')).toHaveAttribute('aria-busy', 'false')
  fireEvent.keyDown(input, { key: 'Enter' })

  expect(onChange).toHaveBeenLastCalledWith(DENVER)
})

test('the list closes when focus leaves the box by the keyboard', async () => {
  const { input } = setup()
  const next = document.body.appendChild(document.createElement('button'))
  await type(input, 'denv')
  expect(screen.getByRole('listbox')).toBeInTheDocument()

  fireEvent.blur(input, { relatedTarget: next })

  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  next.remove()
})

test('old suggestions do not come back after the text was cleared', async () => {
  const { input } = setup()
  await type(input, 'denv')

  fireEvent.change(input, { target: { value: '' } })
  fireEvent.change(input, { target: { value: 'bo' } })

  expect(screen.queryByRole('option')).not.toBeInTheDocument()
})
