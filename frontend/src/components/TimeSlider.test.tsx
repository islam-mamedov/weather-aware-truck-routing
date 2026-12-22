import { fireEvent, render, screen } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { expect, test, vi } from 'vitest'
import { makeHeatmap } from '../test/fixtures'
import { TimeSlider } from './TimeSlider'

type Props = ComponentProps<typeof TimeSlider>

function show(changes: Partial<Props> = {}) {
  const props: Props = {
    hours: 48,
    hour: 0,
    onHourChange: vi.fn(),
    playing: false,
    onPlayingChange: vi.fn(),
    departure: '2026-12-23T13:20:00Z',
    heat: { status: 'ready', heatmap: makeHeatmap() },
    onRetry: vi.fn(),
    shaded: true,
    onShadedChange: vi.fn(),
    truckNote: 'Route A: the truck is at mile 0 of 100.',
    ...changes,
  }
  render(<TimeSlider {...props} />)
  return props
}

const slider = () => screen.getByRole('slider', { name: 'Hours after departure' })

test('the slider runs from departure to 48 hours later, an hour at a time', () => {
  show()

  expect(slider()).toHaveAttribute('min', '0')
  expect(slider()).toHaveAttribute('max', '48')
  expect(slider()).toHaveAttribute('step', '1')
  expect(slider()).toHaveValue('0')
  expect(screen.getByText('Leave')).toBeInTheDocument()
  expect(['+12 h', '+24 h', '+36 h', '+48 h'].every((tick) => screen.getByText(tick))).toBe(true)
})

test('the slider reaches as far as the forecast does', () => {
  show({ hours: 24 })

  expect(slider()).toHaveAttribute('max', '24')
  expect(screen.getByText('+24 h')).toBeInTheDocument()
  expect(screen.queryByText('+36 h')).not.toBeInTheDocument()
})

test('the chosen hour is shown as a local day and time', () => {
  // The tests run in Denver time: 13:20 UTC is 6:20 in the morning.
  show({ hour: 0 })
  expect(screen.getByText('Wed 6:20 AM')).toBeInTheDocument()
  expect(screen.getByText('Departure')).toBeInTheDocument()
  expect(slider()).toHaveAttribute('aria-valuetext', 'Wed 6:20 AM, departure')
})

test('later hours say how long after departure they are', () => {
  show({ hour: 29 })

  expect(screen.getByText('Thu 11:20 AM')).toBeInTheDocument()
  expect(screen.getByText('+29 h')).toBeInTheDocument()
  expect(slider()).toHaveAttribute('aria-valuetext', 'Thu 11:20 AM, 29 hours after departure')
})

test('one hour is not called "1 hours"', () => {
  show({ hour: 1 })

  expect(slider()).toHaveAttribute('aria-valuetext', 'Wed 7:20 AM, 1 hour after departure')
})

test('moving the slider reports the new hour as a number', () => {
  const props = show()

  fireEvent.change(slider(), { target: { value: '17' } })

  expect(props.onHourChange).toHaveBeenCalledWith(17)
})

test('the play button starts and pauses the forecast', () => {
  const stopped = show({ playing: false })
  fireEvent.click(screen.getByRole('button', { name: 'Play the forecast hour by hour' }))
  expect(stopped.onPlayingChange).toHaveBeenCalledWith(true)
})

test('while playing, the button pauses', () => {
  const playing = show({ playing: true })
  fireEvent.click(screen.getByRole('button', { name: 'Pause the forecast' }))
  expect(playing.onPlayingChange).toHaveBeenCalledWith(false)
})

test('the shading can be switched off, and the explanation goes with it', () => {
  const props = show()
  expect(
    screen.getByText(/route colours are the risk when the truck gets there/),
  ).toBeInTheDocument()

  fireEvent.click(screen.getByRole('checkbox', { name: 'Weather shading' }))

  expect(props.onShadedChange).toHaveBeenCalledWith(false)
})

test('with the shading off only the truck note is shown', () => {
  show({ shaded: false })

  expect(screen.getByRole('checkbox', { name: 'Weather shading' })).not.toBeChecked()
  expect(screen.getByText(/the truck is at mile 0 of 100/)).toBeInTheDocument()
  expect(screen.queryByText(/route colours/)).not.toBeInTheDocument()
})

test('loading is announced, and the slider already works', () => {
  show({ heat: { status: 'loading' } })

  expect(screen.getByRole('status')).toHaveTextContent('Loading the area weather…')
  expect(slider()).toBeEnabled()
})

test('a failure is explained and can be retried', () => {
  const props = show({ heat: { status: 'failed', message: 'The weather service is busy.' } })

  expect(screen.getByRole('alert')).toHaveTextContent('The weather service is busy.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(props.onRetry).toHaveBeenCalledTimes(1)
})
