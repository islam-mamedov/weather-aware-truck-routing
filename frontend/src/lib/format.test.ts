import { describe, expect, test } from 'vitest'
import {
  formatDayTime,
  formatDuration,
  formatFullTime,
  formatHoursAfter,
  formatMiles,
  formatPounds,
  formatRate,
  formatWind,
  fromLocalInputValue,
  nextFullHour,
  toLocalInputValue,
} from './format'

describe('formatDuration', () => {
  test.each([
    [0, '0 min'],
    [59 * 60, '59 min'],
    [3600, '1 h'],
    [22_560, '6 h 16 min'],
    // 59 minutes 40 seconds rounds up to the hour instead of reading "60 min".
    [3580, '1 h'],
    [7199, '2 h'],
  ])('%d seconds reads %s', (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text)
  })
})

test('distances keep one decimal and group thousands', () => {
  expect(formatMiles(439.8)).toBe('439.8 mi')
  expect(formatMiles(25)).toBe('25.0 mi')
  expect(formatMiles(2790.44)).toBe('2,790.4 mi')
})

test('weights, wind and rates carry their units', () => {
  expect(formatPounds(42000)).toBe('42,000 lb')
  expect(formatWind(37.4)).toBe('37 mph')
  expect(formatRate(0.105)).toBe('0.10 in/hr')
  expect(formatRate(1)).toBe('1.00 in/hr')
})

test('times are shown in the local zone', () => {
  // The tests run in Denver time, seven hours behind UTC in winter.
  expect(formatDayTime('2026-12-23T13:05:00Z')).toBe('Wed 6:05 AM')
  expect(formatFullTime('2026-12-23T13:05:00Z')).toBe('Wed, Dec 23, 6:05 AM MST')
  // Past midnight UTC is still the evening before in Denver.
  expect(formatDayTime('2026-12-24T03:30:00Z')).toBe('Wed 8:30 PM')
})

test('a number of hours after a time is shown as a day and time', () => {
  expect(formatHoursAfter('2026-12-23T13:20:00Z', 0)).toBe('Wed 6:20 AM')
  expect(formatHoursAfter('2026-12-23T13:20:00Z', 5)).toBe('Wed 11:20 AM')
  expect(formatHoursAfter('2026-12-23T13:20:00Z', 48)).toBe('Fri 6:20 AM')
})

describe('the departure input', () => {
  test('a date becomes local wall-clock text and back', () => {
    const date = new Date('2026-12-23T13:05:00Z')
    expect(toLocalInputValue(date)).toBe('2026-12-23T06:05')
    expect(fromLocalInputValue('2026-12-23T06:05')?.toISOString()).toBe('2026-12-23T13:05:00.000Z')
  })

  test('single-digit months, days and hours are padded', () => {
    expect(toLocalInputValue(new Date(2027, 0, 5, 4, 7))).toBe('2027-01-05T04:07')
  })

  test.each(['', 'tomorrow', '2026-12-23', '2026-13-45T99:99'])('%j is not a date', (value) => {
    expect(fromLocalInputValue(value)).toBeNull()
  })

  test('the default departure is the start of the next hour', () => {
    expect(nextFullHour(new Date(2026, 11, 23, 6, 5, 30))).toEqual(new Date(2026, 11, 23, 7, 0, 0))
    expect(nextFullHour(new Date(2026, 11, 23, 23, 59))).toEqual(new Date(2026, 11, 24, 0, 0, 0))
    // Already on the hour: still the next one, so the trip is never in the past.
    expect(nextFullHour(new Date(2026, 11, 23, 6, 0, 0))).toEqual(new Date(2026, 11, 23, 7, 0, 0))
  })
})
