import type { RuleName } from '../types/api'

export const RULES: RuleName[] = ['max_region_count', 'max_total_area_percent', 'max_region_length_mm']

const HIGHEST: Record<RuleName, number> = {
  max_region_count: 100,
  max_total_area_percent: 100,
  max_region_length_mm: 1000,
}

/** A typed number, with a comma or a point. Null: empty field. NaN: not a valid positive number. */
export function parseNumber(text: string, highest: number, whole = false): number | null {
  const trimmed = text.trim()
  if (trimmed === '') return null
  if (!/^\d+([.,]\d+)?$/.test(trimmed)) return Number.NaN
  const value = Number(trimmed.replace(',', '.'))
  return value > 0 && value <= highest && (!whole || Number.isInteger(value)) ? value : Number.NaN
}

export const parseRule = (rule: RuleName, text: string) =>
  parseNumber(text, HIGHEST[rule], rule === 'max_region_count')
