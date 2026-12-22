import type { Heatmap } from '../api/types'
import { LEVEL_COLOR, RISK_LEVELS } from './risk'

/**
 * A heatmap prepared for drawing: the grid laid out as rows and columns, and,
 * for every pixel of the picture, which four grid points it lies between and
 * how much each one counts. Drawing an hour is then a single pass over the
 * pixels, fast enough to follow a dragged slider.
 */
export type HeatField = {
  /** How many moments there are: hour 0 to the last hour. */
  frames: number
  /** How many grid points the layout has, the empty ring round the data included. */
  points: number
  width: number
  height: number
  /** The corners of the picture on the map. */
  west: number
  south: number
  east: number
  north: number
  /** Risk score per grid point and hour, as [point * frames + hour]; NaN where unknown. */
  scores: Float32Array
  /** Four grid points per pixel, and the weight of each. */
  corners: Int32Array
  weights: Float32Array
}

/**
 * What the picture shows at one moment: a risk score per grid point, and how
 * much that point shows at all (1 with a forecast, 0 without).
 */
export type HeatSnapshot = {
  scores: Float32Array
  presence: Float32Array
}

/** Pixels per grid cell. The map smooths between pixels, so this can be small. */
export const PIXELS_PER_CELL = 8
const WORST = RISK_LEVELS.length - 1
const COLOR_STEPS = 256
/** Low risk is shaded faintly so that it does not drown the map; trouble stands out. */
const FAINTEST = 0.4
/** A snapshot this close to its target counts as arrived. */
const SETTLED = 0.01

const toRadians = (degrees: number) => (degrees * Math.PI) / 180
/** A latitude's height on the map, which stretches toward the poles. */
const mapY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + toRadians(lat) / 2))
const latitudeAt = (y: number) => ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI

export function buildField(heatmap: Heatmap, pixelsPerCell = PIXELS_PER_CELL): HeatField | null {
  const { cells, cell_degrees: cell } = heatmap
  if (cells.length === 0) return null
  const frames = heatmap.hours + 1

  // Where each cell sits on the grid, counted in whole cells.
  const column = (lon: number) => Math.round(lon / cell)
  const row = (lat: number) => Math.round(lat / cell)
  let firstColumn = Infinity
  let lastColumn = -Infinity
  let firstRow = Infinity
  let lastRow = -Infinity
  for (const { lat, lon } of cells) {
    firstColumn = Math.min(firstColumn, column(lon))
    lastColumn = Math.max(lastColumn, column(lon))
    firstRow = Math.min(firstRow, row(lat))
    lastRow = Math.max(lastRow, row(lat))
  }
  // One empty ring of grid points all round, so the colour can fade out to nothing.
  firstColumn -= 1
  lastColumn += 1
  firstRow -= 1
  lastRow += 1
  const columns = lastColumn - firstColumn + 1
  const rows = lastRow - firstRow + 1
  const points = columns * rows

  const scores = new Float32Array(points * frames).fill(NaN)
  for (const { lat, lon, scores: hourly } of cells) {
    const point = (row(lat) - firstRow) * columns + (column(lon) - firstColumn)
    for (let hour = 0; hour < frames; hour++) {
      // Anything that is not a number, a missing list included, is "no forecast".
      const score = hourly?.[hour]
      if (typeof score === 'number' && Number.isFinite(score)) {
        scores[point * frames + hour] = Math.min(Math.max(score, 0), WORST)
      }
    }
  }

  const west = firstColumn * cell
  const east = lastColumn * cell
  const south = firstRow * cell
  const north = lastRow * cell
  const width = (columns - 1) * pixelsPerCell
  const height = (rows - 1) * pixelsPerCell
  const corners = new Int32Array(width * height * 4)
  const weights = new Float32Array(width * height * 4)
  const top = mapY(north)
  const bottom = mapY(south)

  for (let y = 0; y < height; y++) {
    // Rows are evenly spaced on the map, not in latitude, so the picture lines up.
    const lat = latitudeAt(top + ((y + 0.5) / height) * (bottom - top))
    const v = (lat - south) / cell
    const row0 = Math.min(Math.max(Math.floor(v), 0), rows - 2)
    const fv = Math.min(Math.max(v - row0, 0), 1)
    for (let x = 0; x < width; x++) {
      const u = ((x + 0.5) / width) * (columns - 1)
      const column0 = Math.min(Math.floor(u), columns - 2)
      const fu = u - column0
      const pixel = (y * width + x) * 4
      const point = row0 * columns + column0
      corners[pixel] = point
      corners[pixel + 1] = point + 1
      corners[pixel + 2] = point + columns
      corners[pixel + 3] = point + columns + 1
      weights[pixel] = (1 - fu) * (1 - fv)
      weights[pixel + 1] = fu * (1 - fv)
      weights[pixel + 2] = (1 - fu) * fv
      weights[pixel + 3] = fu * fv
    }
  }

  return { frames, points, width, height, west, south, east, north, scores, corners, weights }
}

/** The scores for one hour after departure, the nearest one if the hour is out of range. */
export function snapshotAt(field: HeatField, hour: number): HeatSnapshot {
  const { frames, points } = field
  const frame = Math.min(Math.max(Math.round(hour), 0), frames - 1)
  const scores = new Float32Array(points)
  const presence = new Float32Array(points)
  for (let point = 0; point < points; point++) {
    const score = field.scores[point * frames + frame]
    if (!Number.isNaN(score)) {
      scores[point] = score
      presence[point] = 1
    }
  }
  return { scores, presence }
}

/**
 * Moves what is shown a share of the way toward a target, in place, so that a
 * change of hour blends in over a few screen refreshes and does not snap.
 * Returns true once the target is reached.
 */
export function approach(shown: HeatSnapshot, target: HeatSnapshot, share: number): boolean {
  let arrived = true
  for (let point = 0; point < shown.scores.length; point++) {
    const wanted = target.presence[point]
    if (wanted > 0) {
      // A point just appearing starts at its own score; there is nothing to blend from.
      shown.scores[point] =
        shown.presence[point] === 0
          ? target.scores[point]
          : shown.scores[point] + (target.scores[point] - shown.scores[point]) * share
    }
    shown.presence[point] += (wanted - shown.presence[point]) * share
    const left = Math.max(
      Math.abs(wanted - shown.presence[point]),
      wanted > 0 ? Math.abs(target.scores[point] - shown.scores[point]) : 0,
    )
    if (left > SETTLED) arrived = false
  }
  if (arrived) {
    shown.scores.set(target.scores)
    shown.presence.set(target.presence)
  }
  return arrived
}

function channels(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.slice(1), 16)
  return [value >> 16, (value >> 8) & 0xff, value & 0xff]
}

/**
 * Red, green, blue and strength for every score from 0 to 4.
 *
 * A level's own colour sits at the middle of its band (1.5 for Moderate) and
 * blends into its neighbours' toward the band's edges, so the colour shifts
 * gradually as the weather does. No Travel has no band above it; its colour is
 * reached at 4.
 */
const COLORS = (() => {
  const stops = RISK_LEVELS.map((level, index) => ({
    at: index === WORST ? WORST : index + 0.5,
    color: channels(LEVEL_COLOR[level]),
  }))
  const table = new Uint8ClampedArray(COLOR_STEPS * 4)
  for (let step = 0; step < COLOR_STEPS; step++) {
    const score = (step / (COLOR_STEPS - 1)) * WORST
    let upper = stops.findIndex((stop) => stop.at >= score)
    if (upper === -1) upper = WORST
    const lower = Math.max(upper - 1, 0)
    const span = stops[upper].at - stops[lower].at
    const share = span > 0 ? Math.min(Math.max((score - stops[lower].at) / span, 0), 1) : 0
    for (let channel = 0; channel < 3; channel++) {
      table[step * 4 + channel] =
        stops[lower].color[channel] +
        share * (stops[upper].color[channel] - stops[lower].color[channel])
    }
    // Full strength from the middle of Moderate up; fainter below it.
    const strength = FAINTEST + (1 - FAINTEST) * Math.min(Math.max(score - 0.5, 0), 1)
    table[step * 4 + 3] = strength * 255
  }
  return table
})()

/**
 * Paints a snapshot as red, green, blue and opacity per pixel.
 *
 * A pixel takes its score from the grid points around it, each counting by
 * how close it is, so the colour runs smoothly from one point to the next. A
 * point with no forecast counts for nothing, and the picture fades out toward
 * it rather than guessing.
 */
export function paint(
  field: HeatField,
  snapshot: HeatSnapshot,
  pixels: Uint8ClampedArray<ArrayBuffer> = new Uint8ClampedArray(field.width * field.height * 4),
): Uint8ClampedArray<ArrayBuffer> {
  const { corners, weights } = field
  const { scores, presence } = snapshot
  for (let pixel = 0; pixel < pixels.length; pixel += 4) {
    let known = 0
    let total = 0
    for (let corner = 0; corner < 4; corner++) {
      const point = corners[pixel + corner]
      const weight = weights[pixel + corner] * presence[point]
      known += weight
      total += weight * scores[point]
    }
    if (known < 0.004) {
      pixels[pixel + 3] = 0
      continue
    }
    const color = Math.round((total / known / WORST) * (COLOR_STEPS - 1)) * 4
    pixels[pixel] = COLORS[color]
    pixels[pixel + 1] = COLORS[color + 1]
    pixels[pixel + 2] = COLORS[color + 2]
    pixels[pixel + 3] = known * COLORS[color + 3]
  }
  return pixels
}

/** The picture for one hour after departure. */
export function renderFrame(
  field: HeatField,
  hour: number,
  pixels?: Uint8ClampedArray<ArrayBuffer>,
): Uint8ClampedArray<ArrayBuffer> {
  return paint(field, snapshotAt(field, hour), pixels)
}

/** The picture's corners as the map wants them: clockwise from the top left. */
export function fieldCorners(
  field: HeatField,
): [[number, number], [number, number], [number, number], [number, number]] {
  const { west, south, east, north } = field
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ]
}
