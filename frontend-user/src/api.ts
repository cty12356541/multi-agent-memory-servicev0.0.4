const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? '/api/v1'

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

export type MemoryResponse = {
  request_id: string
  answer: string
  memory_blocks: Array<{
    title: string
    memory_type: string
    reason: string
    namespace: string
    confidence: number
  }>
  writes: Array<{
    target: string
    status: string
    summary: string
  }>
  trace: {
    timing_ms: Record<string, number>
    degradation_info: string[]
    degradation_reasons: string[]
    write_actions: Array<{ target: string; status: string; summary: string }>
    error_message?: string | null
  }
  execution_details: {
    request_text: string
    request_type: string
    plan_reasoning: string
    read_layers: Record<string, number>
    write_targets: Record<string, number>
    planned_recall_layers: string[]
    planned_write_targets: string[]
    memory_titles: string[]
    write_summaries: string[]
  }
}

export type MemoryStreamEvent =
  | { event: 'phase'; name: string; data: Record<string, unknown> }
  | { event: 'answer'; text: string }
  | { event: 'llm_chunk'; text: string }
  | { event: 'log'; level: string; message: string }
  | { event: 'final'; response: MemoryResponse }
  | { event: 'error'; detail: string; error_type?: string }
  | { event: 'ping'; ts: number }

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
  chat(token: string, body: Record<string, unknown>) {
    return request<MemoryResponse>('/chat/query', {
      method: 'POST',
      token,
      body,
    })
  },
  async chatStream(
    token: string,
    body: Record<string, unknown>,
    handlers: {
      onEvent?: (event: MemoryStreamEvent) => void
      onAnswerChunk?: (text: string) => void
      onPhase?: (name: string, data: Record<string, unknown>) => void
    } = {},
  ): Promise<MemoryResponse> {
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
        payload?.detail?.message ||
        payload?.detail ||
        payload?.error ||
        '请求失败，请稍后重试'
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
    }
    if (!response.body) {
      throw new Error('流式响应不可用：response.body 为空')
    }

    const decoder = new TextDecoder()
    const reader = response.body.getReader()
    let buffer = ''
    let finalResponse: MemoryResponse | null = null

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      while (buffer.includes('\n\n')) {
        const idx = buffer.indexOf('\n\n')
        const frame = buffer.slice(0, idx).trim()
        buffer = buffer.slice(idx + 2)
        if (!frame.startsWith('data:')) continue
        const raw = frame.slice(5).trim()
        if (!raw) continue

        let event: MemoryStreamEvent
        try {
          event = JSON.parse(raw) as MemoryStreamEvent
        } catch {
          continue
        }
        handlers.onEvent?.(event)
        if (event.event === 'phase') {
          handlers.onPhase?.(event.name, event.data || {})
        } else if (event.event === 'answer' && event.text) {
          handlers.onAnswerChunk?.(event.text)
        } else if (event.event === 'error') {
          throw new Error(event.detail || '流式请求失败')
        } else if (event.event === 'final') {
          finalResponse = event.response
        }
      }
    }

    if (!finalResponse) {
      throw new Error('流式请求未返回 final 事件')
    }
    return finalResponse
  },
}
