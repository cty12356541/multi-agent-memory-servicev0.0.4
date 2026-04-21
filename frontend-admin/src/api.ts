const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? '/api/v1'

/** Matches backend `AuthenticationError` when access JWT `exp` has passed. */
export function isAccessTokenExpiredError(message: string): boolean {
  return message === 'Bearer token expired' || /token expired/i.test(message)
}

type HttpMethod = 'GET' | 'POST' | 'PATCH'

async function request<T>(
  path: string,
  options: {
    method?: HttpMethod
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
      typeof payload?.detail === 'string'
        ? payload.detail
        : payload?.detail?.message || payload?.error || '请求失败，请稍后重试'
    throw new Error(detail)
  }
  return payload as T
}

export type LoginResponse = {
  user: {
    user_id: string
    username: string
    email?: string | null
    roles: string[]
    token_permission: string
    is_active: boolean
    created_at: string
    updated_at: string
  }
  tokens: {
    access_token: string
    refresh_token: string
    token_type: string
    expires_in: number
  }
}

export type DashboardOverview = {
  overview: {
    total_requests: number
    failed_requests: number
    success_rate: number
    average_duration_ms: number
    read_layers: Record<string, number>
    write_targets: Record<string, number>
    recent_errors: Array<{
      request_id: string
      error_type?: string
      error_message?: string
    }>
  }
  health: Record<string, { status: string; detail: string }>
  metrics: {
    total_requests: number
    total_errors: number
    request_counts: Record<string, number>
    average_durations: Record<string, number>
    nlp_calls: Record<string, number>
  }
}

export type RequestItem = {
  request_id: string
  agent_name: string
  status: string
  duration_ms: number
  trace?: {
    degradation_info?: string[]
    degradation_reasons?: string[]
    timing_ms?: Record<string, number>
    error_message?: string | null
  }
  execution_details?: {
    request_text?: string
    request_type?: string
    plan_reasoning?: string
    read_layers?: Record<string, number>
    write_targets?: Record<string, number>
    write_summaries?: string[]
    memory_titles?: string[]
  }
  answer_preview?: string
  error_type?: string
  error_message?: string
}

export type UsersResponse = {
  items: Array<{
    user_id: string
    username: string
    email?: string | null
    roles: string[]
    token_permission: string
    is_active: boolean
    created_at: string
    updated_at: string
  }>
  total: number
  skip: number
  limit: number
}

export type MemoryActivity = {
  requests: number
  items: Array<{
    request_id: string
    read_layers: Record<string, number>
    write_targets: Record<string, number>
    degradations: string[]
  }>
  total: number
  skip: number
  limit: number
}

export type ApiKeyResponse = {
  key_id: string
  api_key: string
  key_prefix: string
  token_permission: string
}

export type StreamDebugEvent =
  | { event: 'phase'; name: string; data?: Record<string, unknown> }
  | { event: 'answer'; text: string }
  | { event: 'llm_chunk'; text: string }
  | { event: 'log'; level?: string; message?: string }
  | { event: 'final'; response?: { answer?: string } }
  | { event: 'error'; detail?: string; error_type?: string }
  | { event: 'ping'; ts?: number }

export type NLPHealthResponse = {
  status: string
  model: string
  loaded: boolean
  features: Record<string, boolean>
}

export const api = {
  baseUrl: API_BASE,
  login(username: string, password: string) {
    return request<LoginResponse>('/auth/login', {
      method: 'POST',
      body: { username, password },
    })
  },
  refresh(refreshToken: string) {
    return request<LoginResponse>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
    })
  },
  register(username: string, email: string, password: string) {
    return request<LoginResponse>('/auth/register', {
      method: 'POST',
      body: { username, email, password },
    })
  },
  me(token: string) {
    return request<LoginResponse['user']>('/auth/me', { token })
  },
  overview(token: string) {
    return request<DashboardOverview>('/dashboard/overview', { token })
  },
  requests(token: string) {
    return request<{ items: RequestItem[] }>('/dashboard/requests', { token })
  },
  requestDetail(token: string, requestId: string) {
    return request<RequestItem>(`/dashboard/request/${requestId}`, { token })
  },
  memoryActivity(token: string, skip: number = 0, limit: number = 10) {
    return request<MemoryActivity>(`/dashboard/memory-activity?skip=${skip}&limit=${limit}`, { token })
  },
  users(token: string, skip: number = 0, limit: number = 10) {
    return request<UsersResponse>(`/admin/users?skip=${skip}&limit=${limit}`, { token })
  },
  updateUserRoles(token: string, userId: string, roles: string[]) {
    return request(`/admin/users/${userId}/roles`, {
      method: 'PATCH',
      token,
      body: { roles },
    })
  },
  updateUserStatus(token: string, userId: string, isActive: boolean) {
    return request(`/admin/users/${userId}/status`, {
      method: 'PATCH',
      token,
      body: { is_active: isActive },
    })
  },
  createApiKey(token: string, userId: string, keyName: string, tokenPermission?: string) {
    return request<ApiKeyResponse>(`/admin/users/${userId}/api-keys`, {
      method: 'POST',
      token,
      body: { key_name: keyName, token_permission: tokenPermission || null },
    })
  },
  nlpHealth() {
    return request<NLPHealthResponse>('/nlp/health')
  },
  async debugStream(
    token: string,
    body: Record<string, unknown>,
    onEvent: (event: StreamDebugEvent) => void,
  ): Promise<void> {
    const response = await fetch(`${API_BASE}/memory/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => null)
      const detail =
        typeof payload?.detail === 'string'
          ? payload.detail
          : payload?.detail?.message || payload?.error || '请求失败，请稍后重试'
      throw new Error(detail)
    }
    if (!response.body) {
      throw new Error('SSE stream is unavailable')
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      while (buffer.includes('\n\n')) {
        const cut = buffer.indexOf('\n\n')
        const frame = buffer.slice(0, cut).trim()
        buffer = buffer.slice(cut + 2)
        if (!frame.startsWith('data:')) continue
        const raw = frame.slice(5).trim()
        if (!raw) continue
        try {
          onEvent(JSON.parse(raw) as StreamDebugEvent)
        } catch {
          // ignore malformed non-json frame
        }
      }
    }
  },
}
