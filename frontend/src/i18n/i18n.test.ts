import { expect, it } from 'vitest'
import { en } from './en'
import { createFormats } from './format'
import { fr } from './fr'

function texts(value: unknown): string[] {
  if (typeof value === 'string') return [value]
  if (typeof value === 'function') return [String(value('1', '2', '3'))]
  if (typeof value === 'object' && value !== null) return Object.values(value).flatMap(texts)
  return []
}

it('has every text in both languages', () => {
  expect(texts(fr).length).toBe(texts(en).length)
  expect(texts(fr).every((text, index) => text.trim() !== '' || texts(en)[index] === '')).toBe(true)
})

it('never lets French punctuation start a line', () => {
  expect(fr.result.deleteTitle('INS-0001')).toBe('Supprimer INS-0001\u00a0?')
  expect(texts(fr).filter((text) => / [:;?!%»]/.test(text))).toEqual([])
})

it('uses the singular for zero in French only', () => {
  expect(fr.history.count('0', 0)).toBe('0 contrôle')
  expect(en.history.count('0', 0)).toBe('0 inspections')
})

it('writes numbers as each language does', () => {
  expect(createFormats('fr').score(2.359)).toBe('2,36')
  expect(createFormats('en').score(2.359)).toBe('2.36')
  expect(createFormats('en').calendarDay('2026-12-01')).toBe('1 Dec')
})
