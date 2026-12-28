import type { ScoreScale } from '../types/api'

export interface Domain {
  min: number
  max: number
}

/** Range shown by the ruler, in proportion to the distance between the two limits. `scores` widen
 * it when needed, so that a marker is never outside. */
export function rulerDomain(scale: ScoreScale, scores: number[] = []): Domain {
  const gap = scale.upper_threshold - scale.lower_threshold
  return {
    min: Math.min(scale.normal_median - 2.5 * gap, ...scores.map((score) => score - 0.5 * gap)),
    max: Math.max(scale.upper_threshold + 6 * gap, ...scores.map((score) => score + 0.5 * gap)),
  }
}

/** Position in percent, kept inside the ruler. */
export function position(value: number, { min, max }: Domain): number {
  return Math.min(100, Math.max(0, (100 * (value - min)) / (max - min)))
}

const STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5]

/** About twenty graduations, one in five being numbered. */
export function graduations({ min, max }: Domain): { value: number; major: boolean }[] {
  const step = STEPS.find((candidate) => candidate >= (max - min) / 24) ?? 10
  const first = Math.ceil(min / step)
  const last = Math.floor(max / step)
  return Array.from({ length: Math.max(0, last - first + 1) }, (_, index) => ({
    value: (first + index) * step,
    major: (first + index) % 5 === 0,
  }))
}

/** Stack the marks that share a column: `level` counts from the ruler upwards. */
export function stack<T extends { score: number }>(points: T[], domain: Domain, columns: number) {
  const heights = new Map<number, number>()
  return points
    .toSorted((a, b) => a.score - b.score)
    .map((point) => {
      const column = Math.min(columns - 1, Math.floor((position(point.score, domain) / 100) * columns))
      const level = heights.get(column) ?? 0
      heights.set(column, level + 1)
      return { point, column, level }
    })
}
