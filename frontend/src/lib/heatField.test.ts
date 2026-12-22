import { expect, test } from 'vitest'
import type { Heatmap } from '../api/types'
import { makeHeatmap } from '../test/fixtures'
import { approach, buildField, fieldCorners, paint, renderFrame, snapshotAt } from './heatField'
import type { HeatField } from './heatField'
import { LEVEL_COLOR } from './risk'

const rgb = (hex: string) => [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16))
const apart = (a: number[], b: number[]) =>
  Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2])

/** A few places on a one-degree grid, each with a score per hour. */
function heatmapOf(cells: Heatmap['cells'], cell_degrees = 1): Heatmap {
  const hours = cells[0].scores.length - 1
  return { departure: '2026-12-23T13:00:00Z', load_lb: 0, hours, cell_degrees, cells }
}

/** Sixteen pixels a cell, so a pixel can be found almost exactly on a place. */
const fine = (heatmap: Heatmap) => buildField(heatmap, 16)!

/** The colour and opacity of the pixel nearest to a place in a painted picture. */
function pixelAt(field: HeatField, pixels: Uint8ClampedArray, [lat, lon]: number[]) {
  const mapY = (value: number) => Math.log(Math.tan(Math.PI / 4 + (value * Math.PI) / 360))
  const across = (lon - field.west) / (field.east - field.west)
  const down = (mapY(field.north) - mapY(lat)) / (mapY(field.north) - mapY(field.south))
  const x = Math.min(field.width - 1, Math.floor(across * field.width))
  const y = Math.min(field.height - 1, Math.floor(down * field.height))
  return Array.from(pixels.slice((y * field.width + x) * 4, (y * field.width + x) * 4 + 4))
}

const shownAt = (field: HeatField, hour: number, at: number[]) =>
  pixelAt(field, renderFrame(field, hour), at)

test('the picture covers the grid plus one empty cell all round', () => {
  const field = buildField(makeHeatmap())!

  // The cells run from 40 to 41 north and 105.5 to 105 west, half a degree apart.
  expect([field.west, field.south, field.east, field.north]).toEqual([-106, 39.5, -104.5, 41.5])
  expect(field.frames).toBe(49)
  expect(field.points).toBe(4 * 5)
  expect([field.width, field.height]).toEqual([3 * 8, 4 * 8])
  expect(fieldCorners(field)).toEqual([
    [-106, 41.5],
    [-104.5, 41.5],
    [-104.5, 39.5],
    [-106, 39.5],
  ])
})

test('places land on their own grid point whatever the rounding of their coordinates', () => {
  // In a computer 0.3 / 0.1 is a hair under 3, and 0.7 / 0.1 a hair under 7.
  const field = fine(
    heatmapOf(
      [
        { lat: 0.3, lon: 0.7, scores: [3.5] },
        { lat: 0.3, lon: 0.8, scores: [0.5] },
        { lat: 0.4, lon: 0.7, scores: [0.5] },
      ],
      0.1,
    ),
  )

  expect(field.points).toBe(4 * 4)
  expect([field.west, field.east].map((lon) => lon.toFixed(1))).toEqual(['0.6', '0.9'])
  expect([field.south, field.north].map((lat) => lat.toFixed(1))).toEqual(['0.2', '0.5'])
  expect(shownAt(field, 0, [0.3, 0.7]).slice(0, 3)).toEqual(rgb(LEVEL_COLOR.severe))
})

test("the middle of a level's band is drawn in the level's colour", () => {
  const field = fine(makeHeatmap())

  for (const [at, level] of [
    [[40, -105.5], 'low'],
    [[40.5, -105.5], 'moderate'],
    [[40.5, -105], 'high'],
    [[41, -105.5], 'severe'],
    [[41, -105], 'no_travel'],
  ] as const) {
    // The nearest pixel is a sliver off the place itself, so nearly the pure colour.
    expect(apart(shownAt(field, 0, [...at]), rgb(LEVEL_COLOR[level]))).toBeLessThan(40)
  }
})

test('the colour shifts gradually with the score, not in steps', () => {
  const field = fine(heatmapOf([{ lat: 40, lon: -100, scores: [0, 0.5, 1, 1.5, 2, 3.75, 4] }]))
  const colorAt = (hour: number) => shownAt(field, hour, [40, -100]).slice(0, 3)
  const low = rgb(LEVEL_COLOR.low)
  const moderate = rgb(LEVEL_COLOR.moderate)

  // Anywhere in the lower half of Low is plain Low.
  expect(colorAt(0)).toEqual(low)
  expect(colorAt(1)).toEqual(low)
  // The edge between Low and Moderate is halfway between their colours.
  expect(apart(colorAt(2), low)).toBeGreaterThan(60)
  expect(apart(colorAt(2), moderate)).toBeGreaterThan(60)
  expect(apart(colorAt(2), low) - apart(colorAt(2), moderate)).toBeLessThan(12)
  expect(apart(colorAt(3), moderate)).toBeLessThan(6)
  // Halfway from the middle of Severe to No Travel.
  const nearTop = colorAt(5)
  expect(apart(nearTop, rgb(LEVEL_COLOR.severe))).toBeGreaterThan(40)
  expect(apart(nearTop, rgb(LEVEL_COLOR.no_travel))).toBeGreaterThan(40)
  expect(colorAt(6)).toEqual(rgb(LEVEL_COLOR.no_travel))
})

test('low risk is shaded faintly and trouble at full strength', () => {
  const field = fine(heatmapOf([{ lat: 40, lon: -100, scores: [0.2, 1, 1.5, 4] }]))
  const strength = [0, 1, 2, 3].map((hour) => shownAt(field, hour, [40, -100])[3])

  expect(strength[0]).toBeGreaterThan(80)
  expect(strength[0]).toBeLessThan(110)
  expect(strength[1]).toBeGreaterThan(strength[0])
  expect(strength[1]).toBeLessThan(strength[2])
  expect(strength[2]).toBeGreaterThan(235)
  expect(strength[3]).toBeGreaterThan(235)
})

test('halfway between two places the score is halfway between theirs', () => {
  // The middle of Low in the west, the middle of High in the east: Moderate between.
  const field = fine(
    heatmapOf([
      { lat: 40, lon: -101, scores: [0.5] },
      { lat: 40, lon: -100, scores: [2.5] },
    ]),
  )

  expect(apart(shownAt(field, 0, [40, -100.5]), rgb(LEVEL_COLOR.moderate))).toBeLessThan(25)
})

test('the colour fades out away from the grid, and the corners are clear', () => {
  const field = fine(heatmapOf([{ lat: 40, lon: -100, scores: [3.5] }]))
  const pixels = renderFrame(field, 0)
  const alphaAt = (at: number[]) => pixelAt(field, pixels, at)[3]

  expect(alphaAt([40, -100])).toBeGreaterThan(200)
  expect(alphaAt([40, -100.5])).toBeGreaterThan(90)
  expect(alphaAt([40, -100.5])).toBeLessThan(160)
  expect(alphaAt([40, -100.95])).toBeLessThan(30)
  // The very first pixel is the top-left corner of the picture.
  expect(pixels[3]).toBeLessThan(5)
  // The colour stays the place's own all the way out; only the opacity drops.
  expect(pixelAt(field, pixels, [40, -100.5]).slice(0, 3)).toEqual(rgb(LEVEL_COLOR.severe))
})

test('a place with no forecast for an hour is left clear, not guessed', () => {
  const field = fine(
    heatmapOf([
      { lat: 40, lon: -101, scores: [3.5, null, 3.5] },
      { lat: 40, lon: -100, scores: [0.5, null, null] },
    ]),
  )

  expect(shownAt(field, 0, [40, -100.5])[3]).toBeGreaterThan(150)
  expect(renderFrame(field, 1).every((value) => value === 0)).toBe(true)
  // With one neighbour missing, the other's colour is used unmixed.
  expect(shownAt(field, 2, [40, -100.5]).slice(0, 3)).toEqual(rgb(LEVEL_COLOR.severe))
  expect(shownAt(field, 2, [40, -100])[3]).toBeLessThan(30)
})

test('a list of scores that is too short, or holds something odd, gives no shading there', () => {
  const scores = [0.5, 'x', undefined] as unknown as number[]
  const field = fine({ ...heatmapOf([{ lat: 40, lon: -100, scores }]), hours: 3 })

  expect(shownAt(field, 0, [40, -100])[3]).toBeGreaterThan(80)
  for (const hour of [1, 2, 3]) expect(shownAt(field, hour, [40, -100])[3]).toBe(0)

  const none = fine(heatmapOf([{ lat: 40, lon: -100, scores: [0.5] }]))
  const broken = fine({
    ...heatmapOf([{ lat: 40, lon: -100, scores: [0.5] }]),
    cells: [{ lat: 40, lon: -100 } as Heatmap['cells'][number]],
  })
  expect(shownAt(none, 0, [40, -100])[3]).toBeGreaterThan(80)
  expect(shownAt(broken, 0, [40, -100])[3]).toBe(0)
})

test('a score outside 0 to 4 is drawn as the nearest end', () => {
  const field = fine(heatmapOf([{ lat: 40, lon: -100, scores: [-2, 9] }]))

  expect(shownAt(field, 0, [40, -100]).slice(0, 3)).toEqual(rgb(LEVEL_COLOR.low))
  expect(shownAt(field, 1, [40, -100]).slice(0, 3)).toEqual(rgb(LEVEL_COLOR.no_travel))
})

test('each hour has its own picture, and an hour out of range shows the nearest one', () => {
  const field = buildField(heatmapOf([{ lat: 40, lon: -100, scores: [0.5, 4, 2.5] }]))!
  const frames = [0, 1, 2].map((hour) => renderFrame(field, hour))

  expect(frames[0]).not.toEqual(frames[1])
  expect(frames[1]).not.toEqual(frames[2])
  expect(renderFrame(field, -3)).toEqual(frames[0])
  expect(renderFrame(field, 99)).toEqual(frames[2])
})

test('rows follow the map, which stretches toward the north', () => {
  const field = fine(
    heatmapOf(
      [
        { lat: 50, lon: 0, scores: [0] },
        { lat: 60, lon: 0, scores: [4] },
        { lat: 70, lon: 0, scores: [0] },
      ],
      10,
    ),
  )
  const pixels = renderFrame(field, 0)
  const column = Math.floor(field.width / 2)
  const purple = rgb(LEVEL_COLOR.no_travel)
  const offPurple = Array.from({ length: field.height }, (_, y) => {
    const pixel = (y * field.width + column) * 4
    return apart(Array.from(pixels.slice(pixel, pixel + 3)), purple)
  })
  const darkest = offPurple.indexOf(Math.min(...offPurple))

  // The picture runs from 80 north down to 40 north. On a web map the 60th
  // parallel is two thirds of the way down it, not halfway as it is in degrees.
  expect(darkest / field.height).toBeGreaterThan(0.63)
  expect(darkest / field.height).toBeLessThan(0.71)
})

test('a pixel buffer can be reused from one hour to the next', () => {
  const field = buildField(makeHeatmap())!
  const buffer = new Uint8ClampedArray(field.width * field.height * 4)

  expect(renderFrame(field, 0, buffer)).toBe(buffer)
  expect(buffer.some((value) => value > 0)).toBe(true)
})

test('a heatmap with no places has no picture', () => {
  expect(buildField(makeHeatmap({ cells: [] }))).toBeNull()
})

test('a change of hour blends in step by step and then arrives exactly', () => {
  const field = buildField(heatmapOf([{ lat: 40, lon: -100, scores: [0, 4] }]))!
  const place = snapshotAt(field, 0).presence.indexOf(1)
  const shown = snapshotAt(field, 0)
  const target = snapshotAt(field, 1)

  expect(approach(shown, target, 0.5)).toBe(false)
  expect(shown.scores[place]).toBeCloseTo(2)
  expect(approach(shown, target, 0.5)).toBe(false)
  expect(shown.scores[place]).toBeCloseTo(3)

  let steps = 0
  while (!approach(shown, target, 0.5)) steps++
  expect(steps).toBeLessThan(12)
  expect(shown).toEqual(target)
  // The picture painted from where the blend ended is the hour's own picture.
  expect(paint(field, shown)).toEqual(renderFrame(field, 1))
})

test('a forecast that ends fades out, and one that starts fades in at its own colour', () => {
  const field = buildField(heatmapOf([{ lat: 40, lon: -100, scores: [3.5, null, 1.5] }]))!
  const place = snapshotAt(field, 0).presence.indexOf(1)
  const shown = snapshotAt(field, 0)

  // Fading out: the score stays what it was while the strength drops.
  approach(shown, snapshotAt(field, 1), 0.5)
  expect(shown.presence[place]).toBeCloseTo(0.5)
  expect(shown.scores[place]).toBeCloseTo(3.5)
  while (!approach(shown, snapshotAt(field, 1), 0.5));
  expect(shown.presence[place]).toBe(0)

  // Fading in: no blend from the stale Severe score left behind.
  approach(shown, snapshotAt(field, 2), 0.5)
  expect(shown.presence[place]).toBeCloseTo(0.5)
  expect(shown.scores[place]).toBeCloseTo(1.5)
})

test('a full step lands on the target at once', () => {
  const field = buildField(makeHeatmap())!
  const shown = snapshotAt(field, 0)
  const target = snapshotAt(field, 30)

  expect(approach(shown, target, 1)).toBe(true)
  expect(shown).toEqual(target)
})
