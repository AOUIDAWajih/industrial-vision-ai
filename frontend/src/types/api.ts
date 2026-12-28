/** Mirrors backend/app/schemas/health.py. */
export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
}
