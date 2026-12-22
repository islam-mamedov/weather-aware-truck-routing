import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { TripForm, type Trip } from './TripForm'

// Wednesday 23 December 2026, 06:05 in Denver.
const NOW = new Date('2026-12-23T13:05:00Z')

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
})

afterEach(() => {
  vi.useRealTimers()
})

function setup(serverErrors = {}) {
  const onSubmit = vi.fn<(trip: Trip) => void>()
  const view = render(<TripForm busy={false} serverErrors={serverErrors} onSubmit={onSubmit} />)
  return { onSubmit, ...view }
}

const example = () => screen.getByRole('button', { name: 'Cheyenne to Salt Lake City' })
const departure = () => screen.getByLabelText('Departure') as HTMLInputElement
const load = () => screen.getByLabelText('Load weight (lb)') as HTMLInputElement

test('the form opens on the next full hour, local time', () => {
  setup()
  expect(departure().value).toBe('2026-12-23T07:00')
  expect(screen.getByText(/Your local time \(Mountain Standard Time\)/)).toBeInTheDocument()
})

test('an example fills the places and sends the trip in UTC', () => {
  const { onSubmit } = setup()

  fireEvent.click(example())

  expect(onSubmit).toHaveBeenCalledTimes(1)
  const trip = onSubmit.mock.calls[0][0]
  expect(trip.from.label).toBe('Cheyenne, WY')
  expect(trip.to.label).toBe('Salt Lake City, UT')
  expect(trip.request).toEqual({
    origin: { lat: 41.14024, lon: -104.8188 },
    destination: { lat: 40.75848, lon: -111.88814 },
    departure: '2026-12-23T14:00:00.000Z',
    load_lb: 40000,
  })
  expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue('Cheyenne, WY')
})

test('a chosen spacing, load and time are sent', () => {
  const { onSubmit } = setup()
  fireEvent.click(screen.getByRole('radio', { name: '10 mi' }))
  fireEvent.change(load(), { target: { value: '42500' } })
  fireEvent.change(departure(), { target: { value: '2026-12-24T18:30' } })

  fireEvent.click(example())

  expect(onSubmit.mock.calls[0][0].request).toMatchObject({
    departure: '2026-12-25T01:30:00.000Z',
    load_lb: 42500,
    interval_miles: 10,
  })
})

test('Auto spacing leaves the choice to the server', () => {
  const { onSubmit } = setup()
  fireEvent.click(screen.getByRole('radio', { name: '50 mi' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Auto' }))

  fireEvent.click(example())

  expect(onSubmit.mock.calls[0][0].request).not.toHaveProperty('interval_miles')
})

test('missing places are asked for and nothing is sent', () => {
  const { onSubmit } = setup()

  fireEvent.click(screen.getByRole('button', { name: 'Plan trip' }))

  expect(onSubmit).not.toHaveBeenCalled()
  expect(screen.getByText('Pick a starting place from the list.')).toBeInTheDocument()
  expect(screen.getByText('Pick a destination from the list.')).toBeInTheDocument()
})

test.each([
  ['', /Enter the load weight/],
  ['-1', /from 0 to 100,000 lb/],
  ['100001', /from 0 to 100,000 lb/],
])('a load of %j is refused', (value, message) => {
  const { onSubmit } = setup()
  fireEvent.change(load(), { target: { value } })

  fireEvent.click(example())

  expect(onSubmit).not.toHaveBeenCalled()
  expect(screen.getByText(message)).toBeInTheDocument()
})

test.each([
  ['0', 0],
  ['100000', 100000],
])('a load of %s lb is accepted', (value, pounds) => {
  const { onSubmit } = setup()
  fireEvent.change(load(), { target: { value } })

  fireEvent.click(example())

  expect(onSubmit.mock.calls[0][0].request.load_lb).toBe(pounds)
})

test.each([
  ['', /Enter a departure date and time/],
  // More than an hour ago.
  ['2026-12-23T05:00', /has passed/],
  // More than seven days ahead.
  ['2026-12-30T06:10', /7 days ahead/],
])('a departure of %j is refused', (value, message) => {
  const { onSubmit } = setup()
  fireEvent.change(departure(), { target: { value } })

  fireEvent.click(example())

  expect(onSubmit).not.toHaveBeenCalled()
  expect(screen.getByText(message)).toBeInTheDocument()
})

test.each(['2026-12-23T05:10', '2026-12-30T06:00'])(
  'a departure of %s is inside the allowed window',
  (value) => {
    const { onSubmit } = setup()
    fireEvent.change(departure(), { target: { value } })

    fireEvent.click(example())

    expect(onSubmit).toHaveBeenCalledTimes(1)
  },
)

test("the server's field messages appear under the fields", () => {
  const { rerender } = setup()

  rerender(
    <TripForm
      busy={false}
      serverErrors={{
        origin: { lat: ['Ensure this value is less than or equal to 90.'] },
        departure: ['Departure is too far ahead.'],
      }}
      onSubmit={() => {}}
    />,
  )

  expect(screen.getByText('Ensure this value is less than or equal to 90.')).toBeInTheDocument()
  expect(screen.getByText('Departure is too far ahead.')).toBeInTheDocument()
})

test('while a plan is loading the form cannot be sent again', () => {
  render(<TripForm busy serverErrors={{}} onSubmit={() => {}} />)

  expect(screen.getByRole('button', { name: 'Planning…' })).toBeDisabled()
  expect(example()).toBeDisabled()
})
