/** Thin client for the local Fluent90 backend (proxied at /api by Vite). */

export class ApiError extends Error {
  status: number
  kind?: string
  constructor(message: string, status: number, kind?: string) {
    super(message)
    this.status = status
    this.kind = kind
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (res.ok) {
    const ct = res.headers.get('content-type') || ''
    return (ct.includes('application/json') ? res.json() : (res.blob() as unknown)) as Promise<T>
  }
  let detail = `Request failed (${res.status})`
  let kind: string | undefined
  try {
    const body = await res.json()
    detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    kind = body.kind
  } catch {
    /* non-JSON error */
  }
  if (res.status === 502 && !kind) detail = 'The local backend is not reachable. Is it running? (./scripts/start.sh)'
  throw new ApiError(detail, res.status, kind)
}

export const api = {
  get: <T = any>(url: string) => fetch(url).then((r) => handle<T>(r)),
  post: <T = any>(url: string, body?: unknown) =>
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  put: <T = any>(url: string, body: unknown) =>
    fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) =>
      handle<T>(r),
    ),
  upload: <T = any>(url: string, fields: Record<string, string | Blob | undefined | null>) => {
    const fd = new FormData()
    for (const [k, v] of Object.entries(fields)) {
      if (v === undefined || v === null) continue
      if (v instanceof Blob) fd.append(k, v, k === 'audio' ? 'recording.wav' : 'file')
      else fd.append(k, v)
    }
    return fetch(url, { method: 'POST', body: fd }).then((r) => handle<T>(r))
  },
}

export const recordingUrl = (id: number) => `/api/recordings/${id}`

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return String(e)
}
