const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? '/api/v1'

export type MemCube = {
  mem_id: string
  type: string
  access_policy?: string
  retention?: string
  sensitivity: string
  content: {
    original_text: string
    entities: string[]
    entity_types: Record<string, string>
    relations: string[]
    temporal: string | null
    emotional: string
    keywords: string[]
    summary: string | null
  }
}

export type MemCubeStoreRequest = {
  memcube: MemCube
  namespace?: string
  agent_id?: string
}

export type MemCubeStoreResponse = {
  success: boolean
  mem_id: string
  message: string
}

export type MemCubeRecallRequest = {
  query: string
  filters?: Record<string, unknown>
  limit?: number
  namespace?: string
  agent_id?: string
}

export type MemCubeRecallResponse = {
  success: boolean
  memcubes: MemCube[]
  total: number
  query: string
}

async function request<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'DELETE'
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

export const memcubeApi = {
  baseUrl: API_BASE,

  async store(
    memcube: MemCube,
    options: {
      namespace?: string
      agent_id?: string
      token?: string
    } = {},
  ): Promise<MemCubeStoreResponse> {
    return request<MemCubeStoreResponse>('/memory/memcube', {
      method: 'POST',
      token: options.token,
      body: {
        memcube,
        namespace: options.namespace ?? 'default',
        agent_id: options.agent_id ?? 'user',
      },
    })
  },

  async recall(
    query: string,
    options: {
      filters?: Record<string, unknown>
      limit?: number
      namespace?: string
      agent_id?: string
      token?: string
    } = {},
  ): Promise<MemCubeRecallResponse> {
    return request<MemCubeRecallResponse>('/memory/recall', {
      method: 'POST',
      token: options.token,
      body: {
        query,
        filters: options.filters ?? null,
        limit: options.limit ?? 10,
        namespace: options.namespace ?? 'default',
        agent_id: options.agent_id ?? 'user',
      },
    })
  },

  async get(
    memId: string,
    options: {
      namespace?: string
      token?: string
    } = {},
  ): Promise<{ success: boolean; memcube: MemCube }> {
    return request<{ success: boolean; memcube: MemCube }>(
      `/memory/memcube/${memId}?namespace=${options.namespace ?? 'default'}`,
      {
        method: 'GET',
        token: options.token,
      },
    )
  },

  async delete(
    memId: string,
    options: {
      namespace?: string
      token?: string
    } = {},
  ): Promise<MemCubeStoreResponse> {
    return request<MemCubeStoreResponse>(
      `/memory/memcube/${memId}?namespace=${options.namespace ?? 'default'}`,
      {
        method: 'DELETE',
        token: options.token,
      },
    )
  },

  async write(
    text: string,
    options: {
      memType?: string
      namespace?: string
      agent_id?: string
      token?: string
    } = {},
  ): Promise<{
    success: boolean
    content: string
    block_id: string
    trace_id: string
    latency_ms: number
  }> {
    return request<{
      success: boolean
      content: string
      block_id: string
      trace_id: string
      latency_ms: number
    }>('/memory/write', {
      method: 'POST',
      token: options.token,
      body: {
        content: text,
        mem_type: options.memType ?? 'knowledge',
        namespace: options.namespace ?? 'default',
        agent_id: options.agent_id ?? 'user',
      },
    })
  },

  async read(
    query: string,
    options: {
      filters?: Record<string, unknown>
      limit?: number
      namespace?: string
      agent_id?: string
      token?: string
    } = {},
  ): Promise<MemCubeRecallResponse> {
    return request<MemCubeRecallResponse>('/memory/read', {
      method: 'POST',
      token: options.token,
      body: {
        query,
        filters: options.filters ?? null,
        limit: options.limit ?? 10,
        namespace: options.namespace ?? 'default',
        agent_id: options.agent_id ?? 'user',
      },
    })
  },
}
