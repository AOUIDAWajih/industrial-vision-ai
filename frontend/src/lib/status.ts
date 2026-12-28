import { CircleCheck, ImageOff, type LucideIcon, OctagonX, TriangleAlert } from 'lucide-react'
import type { Status } from '../types/api'

interface StatusStyle {
  /** Each status has its own shape, so that it never depends on colour alone. */
  icon: LucideIcon
  mark: string
  text: string
  fill: string
  hex: string
}

export const STATUS_STYLES: Record<Status, StatusStyle> = {
  CONFORMING: { icon: CircleCheck, mark: 'text-good', text: 'text-good-ink', fill: 'bg-good', hex: '#1b8a5a' },
  REVIEW_REQUIRED: {
    icon: TriangleAlert,
    mark: 'text-review',
    text: 'text-review-ink',
    fill: 'bg-review',
    hex: '#d98a00',
  },
  NON_CONFORMING: { icon: OctagonX, mark: 'text-bad', text: 'text-bad-ink', fill: 'bg-bad', hex: '#c4362b' },
  UNSUPPORTED_IMAGE: {
    icon: ImageOff,
    mark: 'text-refused',
    text: 'text-refused-ink',
    fill: 'bg-refused',
    hex: '#8a9794',
  },
}
