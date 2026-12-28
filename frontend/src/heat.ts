import type { Heatmap } from './api'

const PIXELS_PER_CELL = 8
const MAX_SCORE = 4

// Score, then red, green, blue. Each level's own colour sits mid-band.
const STOPS = [
  [0, 178, 217, 190],
  [0.7, 63, 155, 95],
  [1.4, 232, 191, 44],
  [2.4, 233, 121, 43],
  [3.4, 203, 36, 49],
  [4, 90, 31, 115],
]

/** Colours for scores 0.00 to 4.00 in steps of 0.01. */
const PALETTE = Array.from({ length: MAX_SCORE * 100 + 1 }, (_, i) => {
  const score = i / 100
  const next = Math.max(1, STOPS.findIndex((stop) => stop[0] >= score))
  const [a, b] = [STOPS[next - 1], STOPS[next]]
  const t = (score - a[0]) / (b[0] - a[0])
  return [1, 2, 3].map((channel) => a[channel] + (b[channel] - a[channel]) * t)
})

/**
 * Prepares a canvas for one heatmap and returns a function that paints any hour.
 *
 * Scores are blended between cells and between hours before colouring, so the field stays
 * smooth in space and time. The blend weights never change, so they are worked out once and
 * a frame is only a weighted sum per visible pixel.
 */
export function createHeatPainter(heatmap: Heatmap) {
  const { cols, rows, cells, scores } = heatmap
  const canvas = document.createElement('canvas')
  canvas.width = cols * PIXELS_PER_CELL
  canvas.height = rows * PIXELS_PER_CELL
  const context = canvas.getContext('2d')!
  const image = context.createImageData(canvas.width, canvas.height)

  const seriesAt = new Int32Array(cols * rows).fill(-1)
  cells.forEach((cell, series) => (seriesAt[cell] = series))

  const pixels: number[] = []
  const neighbours: number[] = []
  const weights: number[] = []
  for (let y = 0; y < canvas.height; y++) {
    for (let x = 0; x < canvas.width; x++) {
      const cx = (x + 0.5) / PIXELS_PER_CELL - 0.5
      const cy = (y + 0.5) / PIXELS_PER_CELL - 0.5
      const found: [number, number][] = []
      let total = 0
      for (const [col, row] of [[0, 0], [1, 0], [0, 1], [1, 1]].map(([dx, dy]) => [Math.floor(cx) + dx, Math.floor(cy) + dy])) {
        const inside = col >= 0 && col < cols && row >= 0 && row < rows
        const series = inside ? seriesAt[row * cols + col] : -1
        const weight = (1 - Math.abs(cx - col)) * (1 - Math.abs(cy - row))
        found.push([Math.max(series, 0), series < 0 ? 0 : weight])
        if (series >= 0) total += weight
      }
      if (total <= 0) continue
      const pixel = y * canvas.width + x
      pixels.push(pixel)
      for (const [series, weight] of found) {
        neighbours.push(series)
        weights.push(weight / total)
      }
      // Fade out where the corridor ends.
      image.data[pixel * 4 + 3] = 255 * total * total * (3 - 2 * total)
    }
  }
  const pixelAt = Int32Array.from(pixels)
  const seriesOf = Int32Array.from(neighbours)
  const weightOf = Float32Array.from(weights)

  function paint(hour: number) {
    const from = Math.floor(hour)
    const to = Math.min(from + 1, scores[0].length - 1)
    const now = scores.map((series) => series[from] + (series[to] - series[from]) * (hour - from))
    for (let i = 0; i < pixelAt.length; i++) {
      let score = 0
      for (let k = i * 4; k < i * 4 + 4; k++) score += now[seriesOf[k]] * weightOf[k]
      const color = PALETTE[Math.min(Math.round(score * 100), PALETTE.length - 1)]
      const offset = pixelAt[i] * 4
      image.data[offset] = color[0]
      image.data[offset + 1] = color[1]
      image.data[offset + 2] = color[2]
    }
    context.putImageData(image, 0, 0)
  }

  return { canvas, paint }
}
