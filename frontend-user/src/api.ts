const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? '/api/v1'

export { nlpApi } from './api/nlp'
export type { NLPProcessResponse, NLPQueryResponse, NLPChunkResponse, NLPFilterResponse, NLPHealthResponse, NLPStreamEvent } from './api/nlp'

export { memcubeApi } from './api/memcube'
export type { MemCube, MemCubeStoreRequest, MemCubeStoreResponse, MemCubeRecallRequest, MemCubeRecallResponse } from './api/memcube'

export type AuthPayload = {
  user: {
    user_id: string
    username: string
    roles: string[]
  }
  tokens: {
    access_token: string
    refresh_token: string
  }
}

export function isAccessTokenExpiredError(message: string): boolean {
  return message === 'Bearer token expired' || /token expired/i.test(message)
}

async function request<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST'
    token?: string
    body?: unknown
  } = {},
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(options.token ? { Authorization: `Bearer ${options.token}` } : {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  })

  const payload = await response.json().catch(() => null)
  if (!response.ok) {
    const detail =
      payload?.detail?.message ||
      payload?.detail ||
      payload?.error ||
      '请求失败，请稍后重试'
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return payload as T
}

export const api = {
  baseUrl: API_BASE,
  login(username: string, password: string) {
    return request<AuthPayload>('/auth/login', {
      method: 'POST',
      body: { username, password },
    })
  },
  register(username: string, email: string, password: string) {
    return request<AuthPayload>('/auth/register', {
      method: 'POST',
      body: { username, email, password },
    })
  },
  refresh(refreshToken: string) {
    return request<AuthPayload>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
    })
  },
}
