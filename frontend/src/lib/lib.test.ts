import { describe, expect, it } from 'vitest'
import { SCALE } from '../test/fakes'
import { upperBoundForZero } from './bounds'
import { smoothPath } from './path'
import { photoProblem } from './photo'
import { graduations, position, rulerDomain, stack } from './ruler'
import { parseRule } from './rules'
import { bounded, WHOLE, zoomAt, zoomOn } from './zoom'

describe('ruler', () => {
  it('keeps the limits in order and widens for an extreme score', () => {
    const domain = rulerDomain(SCALE)
    expect(position(SCALE.lower_threshold, domain)).toBeLessThan(position(SCALE.upper_threshold, domain))
    expect(position(50, domain)).toBe(100)
    expect(position(50, rulerDomain(SCALE, [50]))).toBeLessThan(100)
    expect(position(0.2, rulerDomain(SCALE, [0.2]))).toBeGreaterThan(0)
  })

  it('numbers one graduation in five', () => {
    const marks = graduations({ min: 1.2, max: 3.3 })
    expect(marks.length).toBeGreaterThan(15)
    expect(marks.filter((mark) => mark.major).map((mark) => mark.value.toFixed(1))).toEqual([
      '1.5',
      '2.0',
      '2.5',
      '3.0',
    ])
  })

  it('stacks parts with the same score instead of hiding them', () => {
    const points = [2.5, 2.5, 1.4].map((score) => ({ score }))
    const marks = stack(points, rulerDomain(SCALE), 60)
    expect(marks.map((mark) => mark.level)).toEqual([0, 0, 1])
    expect(marks[1].column).toBe(marks[2].column)
  })
})

describe('zoom', () => {
  it('keeps the point under the pointer in place', () => {
    const at = { x: 0.7, y: 0.4 }
    const seen = (zoom: typeof WHOLE) => zoom.x + (at.x - 0.5) / zoom.scale
    const once = zoomAt({ scale: 2, x: 0.5, y: 0.5 }, 1.5, at)
    expect(seen(once)).toBeCloseTo(0.6)
    expect(zoomAt(once, 1 / 100)).toEqual(WHOLE)
  })

  it('never shows anything beside the photo', () => {
    expect(bounded({ scale: 2, x: 0, y: 1 })).toEqual({ scale: 2, x: 0.25, y: 0.75 })
    const corner = zoomOn({ x: 0, y: 0, width: 0.05, height: 0.05 })
    expect(corner.x).toBeCloseTo(0.5 / corner.scale)
  })
})

describe('tolerances typed by a person', () => {
  it('accepts a comma or a point, and an empty field', () => {
    expect(parseRule('max_total_area_percent', ' 2,5 ')).toBe(2.5)
    expect(parseRule('max_total_area_percent', '2.5')).toBe(2.5)
    expect(parseRule('max_region_count', '')).toBeNull()
  })

  it.each(['0', '-1', 'two', '101', '1e3', '2.5'])('refuses %s regions', (text) => {
    expect(parseRule('max_region_count', text)).toBeNaN()
  })
})

it('refuses files that cannot be a photo before sending them', () => {
  const photo = (type: string, size: number) => {
    const file = new File(['x'], 'nut', { type })
    Object.defineProperty(file, 'size', { value: size })
    return photoProblem(file)?.code
  }
  expect(photo('image/png', 1000)).toBeUndefined()
  expect(photo('application/pdf', 1000)).toBe('UNSUPPORTED_FILE_TYPE')
  expect(photo('image/jpeg', 0)).toBe('EMPTY_FILE')
  expect(photo('image/jpeg', 11 * 1024 * 1024)).toBe('FILE_TOO_LARGE')
})

it('rounds a contour without leaving it', () => {
  expect(
    smoothPath([
      [0, 0],
      [10, 0],
      [10, 10],
    ]),
  ).toBe('M5.0 5.0Q0.0 0.0 5.0 0.0Q10.0 0.0 10.0 5.0Q10.0 10.0 5.0 5.0Z')
  expect(smoothPath([[0, 0]])).toBe('')
})

it('gives the exact upper bound of a rate never observed', () => {
  expect(upperBoundForZero(48)).toBeCloseTo(0.074, 3) // Clopper-Pearson, 95 % two-sided
  expect(upperBoundForZero(11)).toBeCloseTo(0.285, 3)
})
