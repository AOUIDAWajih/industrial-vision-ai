import { ApiError } from '../services/apiError'

const MAX_BYTES = 10 * 1024 * 1024

/** Obvious problems, found before sending anything. The API checks the content itself. */
export function photoProblem(file: File): ApiError | null {
  if (!['image/jpeg', 'image/png'].includes(file.type)) return new ApiError('UNSUPPORTED_FILE_TYPE', null)
  if (file.size === 0) return new ApiError('EMPTY_FILE', null)
  if (file.size > MAX_BYTES) return new ApiError('FILE_TOO_LARGE', null)
  return null
}
