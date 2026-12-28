import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { reportAnswer } from '../services/server'

// Missing from jsdom.
URL.createObjectURL = () => 'blob:test'
URL.revokeObjectURL = () => {}
HTMLElement.prototype.scrollIntoView = () => {}
HTMLDialogElement.prototype.showModal = function showModal() {
  this.open = true
}
HTMLDialogElement.prototype.close = function close() {
  this.open = false
}
window.scrollTo = () => {}
window.matchMedia = (query) =>
  ({
    matches: false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }) as unknown as MediaQueryList

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('iva.locale', 'en')
  reportAnswer(true) // the server is awake unless a test says otherwise
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
