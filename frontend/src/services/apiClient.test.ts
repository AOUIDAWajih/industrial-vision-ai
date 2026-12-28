import { describe, expect, it, vi } from 'vitest'
import { ApiError, apiGet } from './apiClient'

describe('apiGet', () => {
  it('returns the parsed JSON body on success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ value: 42 })))

    await expect(apiGet<{ value: number }>('/anything')).resolves.toEqual({ value: 42 })
  })

  it('throws an ApiError carrying the HTTP status on error responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('boom', { status: 503 })))

    const error = await apiGet('/anything').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(503)
  })

  it('throws an ApiError without status when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    const error = await apiGet('/anything').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBeNull()
  })
})
