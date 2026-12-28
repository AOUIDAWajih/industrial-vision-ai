import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { I18nProvider } from '../i18n/I18nProvider'
import { createQueryClient } from '../lib/queryClient'
import { routes } from '../router'
import type { InspectionDetail, InspectionSummary, ModelInfo, Region, Statistics } from '../types/api'

/** The whole application at an address, with its real router, translations and cache. */
export function openApp(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={createQueryClient()}>
      <I18nProvider>
        <RouterProvider router={router} />
      </I18nProvider>
    </QueryClientProvider>,
  )
  return router
}

type Answer = unknown | ((request: { url: URL; init: RequestInit }) => unknown)

/** Replace the network: `{'GET /api/v1/model': body}`. An unexpected request is an error. */
export function fakeApi(answers: Record<string, Answer>) {
  const fetchMock = vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, 'http://site.test')
    const key = `${init.method ?? 'GET'} ${url.pathname}`
    if (!(key in answers)) throw new Error(`Unexpected request: ${key}`)
    const answer = answers[key]
    const body = typeof answer === 'function' ? await answer({ url, init }) : answer
    if (body instanceof Response) return body
    return body === undefined ? new Response(null, { status: 204 }) : Response.json(body)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export const apiFailure = (status: number, code: string, headers?: HeadersInit) =>
  Response.json({ error: { code, message: code } }, { status, headers })

/** Uploads use XMLHttpRequest: each request receives the next answer. */
export function fakeUploads(answers: { status: number; body: unknown; retryAfter?: string }[]) {
  const sent: { url: string; headers: Record<string, string>; form: FormData }[] = []
  class FakeRequest {
    upload: { onprogress?: (event: object) => void; onload?: () => void } = {}
    onload?: () => void
    onerror?: () => void
    onabort?: () => void
    onloadend?: () => void
    status = 0
    responseText = ''
    private url = ''
    private headers: Record<string, string> = {}
    private retryAfter: string | null = null

    open(_method: string, url: string) {
      this.url = url
    }
    setRequestHeader(name: string, value: string) {
      this.headers[name] = value
    }
    getResponseHeader(name: string) {
      return name === 'Retry-After' ? this.retryAfter : null
    }
    abort() {
      this.onabort?.()
    }
    send(form: FormData) {
      sent.push({ url: this.url, headers: this.headers, form })
      const answer = answers.shift()
      queueMicrotask(() => {
        this.upload.onload?.()
        if (!answer) return // stays pending
        this.status = answer.status
        this.responseText = JSON.stringify(answer.body)
        this.retryAfter = answer.retryAfter ?? null
        this.onload?.()
        this.onloadend?.()
      })
    }
  }
  vi.stubGlobal('XMLHttpRequest', FakeRequest)
  return sent
}

export const SCALE = { normal_median: 1.7, lower_threshold: 1.8, upper_threshold: 2 }

export function summary(changes: Partial<InspectionSummary> = {}): InspectionSummary {
  return {
    id: 'a1',
    reference: 'INS-0001',
    created_at: '2026-12-28T10:00:00Z',
    filename: 'nut.png',
    status: 'NON_CONFORMING',
    score: 2.5,
    score_scale: SCALE,
    region_count: 1,
    ...changes,
  }
}

export const region: Region = {
  position: 1,
  bbox: { x: 100, y: 100, width: 50, height: 40 },
  contours: [
    [
      [100, 100],
      [150, 100],
      [150, 140],
      [100, 140],
    ],
  ],
  area_px: 2000,
  area_percent_of_part: 0.76,
  length_px: 50,
  width_px: 40,
  peak: { x: 120, y: 120 },
  peak_score: 2.5,
  area_mm2: null,
  length_mm: null,
  width_mm: null,
}

export function detail(changes: Partial<InspectionDetail> = {}): InspectionDetail {
  return {
    ...summary(),
    expires_at: '2027-01-27T10:00:00Z',
    upload_width: 700,
    upload_height: 700,
    image_width: 700,
    image_height: 700,
    model: { name: 'fake-model', version: 'abc' },
    model_decision: 'NON_CONFORMING',
    reason: 'NO_TOLERANCE',
    unsupported_reasons: [],
    regions: [region],
    unlocalised_peak: null,
    part_area_px: 262000,
    tolerances: { max_region_count: null, max_total_area_percent: null, max_region_length_mm: null },
    rule_checks: [],
    calibration: { status: 'NOT_CALIBRATED', mm_per_px: null, outer_diameter_mm: null },
    images: { original: '/images/original', heatmap: '/images/heatmap', mask: '/images/mask' },
    analysis_ms: 640,
    ...changes,
  }
}

export function statistics(changes: Partial<Statistics> = {}): Statistics {
  const day = { CONFORMING: 1, REVIEW_REQUIRED: 0, NON_CONFORMING: 1, UNSUPPORTED_IMAGE: 0 }
  return {
    total: 2,
    by_status: day,
    days: [{ day: '2026-12-28', ...day }],
    scores: [
      { id: 'a1', reference: 'INS-0001', status: 'NON_CONFORMING', score: 2.5 },
      { id: 'a2', reference: 'INS-0002', status: 'CONFORMING', score: 1.6 },
    ],
    score_scale: SCALE,
    ...changes,
  }
}

export const modelInfo: ModelInfo = {
  name: 'fake-model',
  version: 'abc',
  backbone: 'none',
  lower_threshold: 1.8,
  upper_threshold: 2,
  normal_median: 1.7,
  validation_metrics: { images: 56, image_auroc: 0.99 },
  test_metrics: {
    images: 59,
    image_auroc: 1,
    pixel_auroc: 0.98,
    'aupro_0.3': 0.95,
    good_images: 11,
    good_rejected: 0,
    defective_images: 48,
    defects_accepted: 0,
    sent_to_review: 4,
  },
  support_limits: { min_side_px: 256, max_aspect_ratio: 1.1 },
  licence: 'test',
}
