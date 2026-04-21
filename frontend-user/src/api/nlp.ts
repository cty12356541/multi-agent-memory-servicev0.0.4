const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? '/api/v1'

export type NLPStreamEvent =
  | { event: 'phase'; name: string; data?: Record<string, unknown> }
  | { event: 'entity'; data: { entity: string; type: string } }
  | { event: 'keyword'; data: { keyword: string; score: number } }
  | { event: 'relation'; data: { subject: string; relation: string; object: string } }
  | { event: 'result'; data: { memcubes: unknown[]; chunk_count: number; total_entities: number; total_keywords: number } }
  | { event: 'error'; detail: string }
  | { event: 'ping'; ts: number }

export type NLPProcessResponse = {
  success: boolean
  memcubes: Array<{
    mem_id: string
    type: string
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
    sensitivity: string
  }>
  chunk_count: number
  total_entities: number
  total_keywords: number
}

export type NLPQueryResponse = {
  success: boolean
  original: string
  entities: string[]
  actions: string[]
  time_range: { type: string; value: number; match?: string } | null
  rewritten: string
  filters: Record<string, unknown>
}

export type NLPChunkResponse = {
  success: boolean
  chunks: Array<{
    text: string
    start: number
    end: number
    score: number
  }>
  total_chunks: number
}

export type NLPFilterResponse = {
  success: boolean
  filters: Record<string, unknown>
}

export type NLPHealthResponse = {
  status: string
  model: string
  loaded: boolean
  features: Record<string, boolean>
}

async function request<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST'
    body?: unknown
  } = {},
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'GET',
    headers: {
      'Content-Type': 'application/json',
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

export const nlpApi = {
  baseUrl: API_BASE,

  async process(
    text: string,
    options: {
      memType?: string
      extractRelations?: boolean
    } = {},
  ): Promise<NLPProcessResponse> {
    return request<NLPProcessResponse>('/nlp/process', {
      method: 'POST',
      body: {
        text,
        mem_type: options.memType ?? 'knowledge',
        extract_relations: options.extractRelations ?? true,
      },
    })
  },

  async query(query: string): Promise<NLPQueryResponse> {
    return request<NLPQueryResponse>('/nlp/query', {
      method: 'POST',
      body: { query },
    })
  },

  async chunk(
    text: string,
    options: {
      chunkSize?: number
      chunkOverlap?: number
      minChunkSize?: number
      maxChunkSize?: number
    } = {},
  ): Promise<NLPChunkResponse> {
    return request<NLPChunkResponse>('/nlp/chunk', {
      method: 'POST',
      body: {
        text,
        chunk_size: options.chunkSize ?? 500,
        chunk_overlap: options.chunkOverlap ?? 50,
        min_chunk_size: options.minChunkSize ?? 100,
        max_chunk_size: options.maxChunkSize ?? 1000,
      },
    })
  },

  async filter(filters: {
    entities?: string[]
    timeRange?: { type: string; value: number }
    keywords?: string[]
    relationTypes?: string[]
  }): Promise<NLPFilterResponse> {
    return request<NLPFilterResponse>('/nlp/filter', {
      method: 'POST',
      body: filters,
    })
  },

  async stream(
    text: string,
    options: {
      memType?: string
      extractRelations?: boolean
    },
    handlers: {
      onEvent?: (event: NLPStreamEvent) => void
      onPhase?: (name: string, data: Record<string, unknown>) => void
      onEntity?: (entity: string, type: string) => void
      onKeyword?: (keyword: string, score: number) => void
      onRelation?: (subject: string, relation: string, object: string) => void
      onResult?: (data: NLPProcessResponse) => void
      onError?: (detail: string) => void
    } = {},
  ): Promise<NLPProcessResponse | null> {
    const response = await fetch(`${API_BASE}/nlp/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        text,
        mem_type: options.memType ?? 'knowledge',
        extract_relations: options.extractRelations ?? true,
      }),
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
    let finalResult: NLPProcessResponse | null = null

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

        let event: NLPStreamEvent
        try {
          event = JSON.parse(raw) as NLPStreamEvent
        } catch {
          continue
        }

        handlers.onEvent?.(event)

        if (event.event === 'phase') {
          handlers.onPhase?.(event.name ?? '', event.data ?? {})
        } else if (event.event === 'entity') {
          handlers.onEntity?.(event.data.entity, event.data.type)
        } else if (event.event === 'keyword') {
          handlers.onKeyword?.(event.data.keyword, event.data.score)
        } else if (event.event === 'relation') {
          handlers.onRelation?.(event.data.subject, event.data.relation, event.data.object)
        } else if (event.event === 'result') {
          finalResult = event.data as unknown as NLPProcessResponse
          handlers.onResult?.(finalResult)
        } else if (event.event === 'error') {
          handlers.onError?.(event.detail ?? 'Unknown error')
        }
      }
    }

    return finalResult
  },

  async health(): Promise<NLPHealthResponse> {
    return request<NLPHealthResponse>('/nlp/health')
  },
}
