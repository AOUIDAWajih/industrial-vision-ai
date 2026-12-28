import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFailure, detail, fakeApi, fakeUploads } from '../test/fakes'
import { getInspection, inspect, saveRules } from './api'
import { ApiError, errorFrom } from './apiError'
import { reportAnswer, serverState, whenReady } from './server'
import { workspaceHasBeenUsed, workspaceKey } from './workspace'

const photo = new File(['pixels'], 'nut.png', { type: 'image/png' })
const RULES = { max_region_count: 1, max_total_area_percent: null, max_region_length_mm: null }

describe('requests', () => {
  it('always sends the same private key', async () => {
    const fetchMock = fakeApi({ 'GET /api/v1/inspections/a1': detail(), 'PUT /api/v1/quality-rules': RULES })
    await getInspection('a1')
    await saveRules(RULES)

    const keys = fetchMock.mock.calls.map(([, init]) => new Headers(init?.headers).get('X-Workspace-Key'))
    expect(keys).toEqual([workspaceKey(), workspaceKey()])
    expect(workspaceKey()).toMatch(/^[A-Za-z0-9_-]{32,128}$/)
    expect(fetchMock.mock.calls[1][1]?.body).toBe(JSON.stringify(RULES))
  })

  it('keeps the error code of the API', async () => {
    fakeApi({ 'GET /api/v1/inspections/a1': () => apiFailure(404, 'NOT_FOUND') })
    await expect(getInspection('a1')).rejects.toMatchObject({ code: 'NOT_FOUND', status: 404 })
  })

  it('tells an answer of the API from an answer of the host', () => {
    expect(errorFrom(503, '{"error":{"code":"BUSY","message":""}}', '5')).toMatchObject({
      code: 'BUSY',
      retryAfterSeconds: 5,
    })
    expect(errorFrom(503, '<html>starting</html>', null).isUnreachable).toBe(true)
    expect(errorFrom(500, 'oops', null).code).toBe('UNKNOWN')
  })
})

describe('server asleep', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    reportAnswer(false)
  })
  afterEach(() => reportAnswer(true))

  it('waits for it, says so, then stops asking', async () => {
    let attempts = 0
    const fetchMock = fakeApi({
      'GET /ready': () => {
        attempts += 1
        if (attempts < 3) throw new TypeError('Failed to fetch')
        return { ready: true, database: true, model: true }
      },
    })
    const both = Promise.all([whenReady(), whenReady()]) // two requests, one series of calls
    await vi.advanceTimersByTimeAsync(3_000)
    expect(serverState()).toBe('waking')
    await vi.advanceTimersByTimeAsync(10_000)
    await both

    expect(serverState()).toBe('ok')
    await vi.advanceTimersByTimeAsync(5 * 60_000)
    await whenReady()
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('accepts an API without its model: the history still works', async () => {
    fakeApi({ 'GET /ready': () => Response.json({ ready: false, database: true, model: false }, { status: 503 }) })
    await expect(whenReady()).resolves.toBeUndefined()
  })

  it('gives up after five minutes', async () => {
    fakeApi({ 'GET /ready': () => new Response('starting', { status: 502 }) })
    const outcome = whenReady().catch((error: unknown) => error)
    await vi.advanceTimersByTimeAsync(6 * 60_000)
    expect(await outcome).toBeInstanceOf(ApiError)
    expect(serverState()).toBe('unreachable')
  })
})

describe('inspect', () => {
  it('waits its turn when the server is busy', async () => {
    vi.useFakeTimers()
    const busy = { status: 503, body: { error: { code: 'BUSY', message: '' } }, retryAfter: '5' }
    const sent = fakeUploads([busy, { status: 201, body: detail() }])
    const steps: string[] = []
    const run = inspect(photo, { signal: new AbortController().signal, onStep: (step) => steps.push(step.name) })
    await vi.advanceTimersByTimeAsync(4_900)
    expect(sent).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(200)

    await expect(run).resolves.toMatchObject({ reference: 'INS-0001' })
    expect(steps).toEqual(['analysing', 'queued', 'analysing'])
    expect((sent[1].form.get('file') as File).name).toBe('nut.png')
    expect(workspaceHasBeenUsed()).toBe(true)
  })

  it('can be cancelled', async () => {
    fakeUploads([])
    const controller = new AbortController()
    const run = inspect(photo, { signal: controller.signal, onStep: () => {} })
    await Promise.resolve()
    controller.abort()
    await expect(run).rejects.toMatchObject({ name: 'AbortError' })
    expect(workspaceHasBeenUsed()).toBe(false)
  })
})
