/** Fetch wrapper: turns the backend error envelope (plan.md §18.1) into a typed ApiError. */

export const API_BASE = '/api/v1'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

interface ErrorEnvelope {
  error: { code: string; message: string; details?: Record<string, unknown> }
}

function isErrorEnvelope(body: unknown): body is ErrorEnvelope {
  if (typeof body !== 'object' || body === null || !('error' in body)) return false
  const err = (body as { error: unknown }).error
  return typeof err === 'object' && err !== null && 'code' in err && 'message' in err
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the QUANTX backend. Is it running on port 8000?')
  }

  const body: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    if (isErrorEnvelope(body)) {
      throw new ApiError(res.status, body.error.code, body.error.message, body.error.details ?? {})
    }
    throw new ApiError(res.status, `HTTP_${res.status}`, res.statusText || 'Request failed')
  }
  return body as T
}
