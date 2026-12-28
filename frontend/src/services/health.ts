import type { HealthResponse } from '../types/api'
import { apiGet } from './apiClient'

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiGet<HealthResponse>('/health', signal)
}
