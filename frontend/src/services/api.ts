/** One function per use of the API. */

import type {
  Calibration,
  InspectionDetail,
  InspectionPage,
  ModelInfo,
  QualityRules,
  Statistics,
  Status,
} from '../types/api'
import { ApiError } from './apiError'
import { getBlob, getJson, putJson, remove, upload } from './apiClient'
import { markWorkspaceUsed } from './workspace'

const ROOT = '/api/v1'
const timezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

export interface HistoryFilters {
  statuses: Status[]
  search: string
  from: string
  to: string
  page: number
}

export const HISTORY_PAGE_SIZE = 20

export function listInspections(filters: HistoryFilters, signal?: AbortSignal, pageSize = HISTORY_PAGE_SIZE) {
  const query = new URLSearchParams({
    page: String(filters.page),
    page_size: String(pageSize),
    timezone: timezone(),
  })
  for (const status of filters.statuses) query.append('status', status)
  if (filters.search) query.set('search', filters.search)
  if (filters.from) query.set('date_from', filters.from)
  if (filters.to) query.set('date_to', filters.to)
  return getJson<InspectionPage>(`${ROOT}/inspections?${query}`, signal)
}

export const getStatistics = (days: number, signal?: AbortSignal) =>
  getJson<Statistics>(`${ROOT}/statistics?${new URLSearchParams({ days: String(days), timezone: timezone() })}`, signal)

export const getInspection = (id: string, signal?: AbortSignal) =>
  getJson<InspectionDetail>(`${ROOT}/inspections/${encodeURIComponent(id)}`, signal)

export const deleteInspection = (id: string) => remove(`${ROOT}/inspections/${encodeURIComponent(id)}`)

export const getImage = (path: string, signal?: AbortSignal) => getBlob(path, signal)

export const getReport = (id: string) => getBlob(`${ROOT}/inspections/${encodeURIComponent(id)}/report`)

export type InspectionStep = { name: 'sending'; share: number } | { name: 'analysing' } | { name: 'queued' }

const MAX_ATTEMPTS = 6

/** Send a photo. The API analyses one photo at a time: when it is busy, wait and try again. */
export async function inspect(
  file: File,
  { signal, onStep }: { signal: AbortSignal; onStep: (step: InspectionStep) => void },
): Promise<InspectionDetail> {
  for (let attempt = 1; ; attempt += 1) {
    const form = new FormData()
    form.append('file', file)
    try {
      const result = await upload<InspectionDetail>(`${ROOT}/inspections`, form, {
        signal,
        onProgress: (share) => onStep(share < 1 ? { name: 'sending', share } : { name: 'analysing' }),
      })
      markWorkspaceUsed()
      return result
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== 'BUSY' || attempt === MAX_ATTEMPTS) throw error
      onStep({ name: 'queued' })
      await pause((error.retryAfterSeconds ?? 5) * 1000, signal)
    }
  }
}

function pause(duration: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const cancel = () => {
      clearTimeout(timer)
      reject(new DOMException('Cancelled', 'AbortError'))
    }
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', cancel)
      resolve()
    }, duration)
    signal.addEventListener('abort', cancel, { once: true })
  })
}

export const getRules = (signal?: AbortSignal) => getJson<QualityRules>(`${ROOT}/quality-rules`, signal)
export const saveRules = (rules: QualityRules) => putJson<QualityRules>(`${ROOT}/quality-rules`, rules)

export const getCalibration = (signal?: AbortSignal) => getJson<Calibration | null>(`${ROOT}/calibration`, signal)
export const deleteCalibration = () => remove(`${ROOT}/calibration`)

export function calibrate(file: File, outerDiameterMm: number): Promise<Calibration> {
  const form = new FormData()
  form.append('file', file)
  form.append('outer_diameter_mm', String(outerDiameterMm))
  return upload<Calibration>(`${ROOT}/calibration`, form)
}

export const getModel = (signal?: AbortSignal) => getJson<ModelInfo>(`${ROOT}/model`, signal)
