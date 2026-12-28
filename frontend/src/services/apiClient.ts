import { ApiError, errorFrom } from './apiError'
import { API_URL, reportAnswer, whenReady } from './server'
import { workspaceKey } from './workspace'

interface RequestOptions {
  method?: 'GET' | 'PUT' | 'DELETE'
  json?: unknown
  signal?: AbortSignal
}

function check(error: ApiError): ApiError {
  reportAnswer(!error.isUnreachable)
  return error
}

async function request(path: string, { method = 'GET', json, signal }: RequestOptions = {}): Promise<Response> {
  await whenReady()
  signal?.throwIfAborted()

  const headers: Record<string, string> = { 'X-Workspace-Key': workspaceKey() }
  if (json !== undefined) headers['Content-Type'] = 'application/json'
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: json === undefined ? undefined : JSON.stringify(json),
      signal,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw check(new ApiError('UNREACHABLE', null))
  }
  if (!response.ok) {
    throw check(errorFrom(response.status, await response.text(), response.headers.get('Retry-After')))
  }
  reportAnswer(true)
  return response
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await (await request(path, { signal })).json()) as T
}

export async function getBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  return (await request(path, { signal })).blob()
}

export async function putJson<T>(path: string, json: unknown): Promise<T> {
  return (await (await request(path, { method: 'PUT', json })).json()) as T
}

export async function remove(path: string): Promise<void> {
  await request(path, { method: 'DELETE' })
}

interface UploadOptions {
  signal?: AbortSignal
  /** Share of the file already sent, from 0 to 1. */
  onProgress?: (share: number) => void
}

/** XMLHttpRequest because fetch cannot report the progress of an upload. */
export async function upload<T>(path: string, form: FormData, { signal, onProgress }: UploadOptions = {}): Promise<T> {
  await whenReady()
  signal?.throwIfAborted()

  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const abort = () => xhr.abort()
    xhr.open('POST', `${API_URL}${path}`)
    xhr.setRequestHeader('X-Workspace-Key', workspaceKey())
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.upload.onload = () => onProgress?.(1)
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        reportAnswer(true)
        resolve(JSON.parse(xhr.responseText) as T)
      } else {
        reject(check(errorFrom(xhr.status, xhr.responseText, xhr.getResponseHeader('Retry-After'))))
      }
    }
    xhr.onerror = () => reject(check(new ApiError('UNREACHABLE', null)))
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))
    xhr.onloadend = () => signal?.removeEventListener('abort', abort)
    signal?.addEventListener('abort', abort)
    xhr.send(form)
  })
}
