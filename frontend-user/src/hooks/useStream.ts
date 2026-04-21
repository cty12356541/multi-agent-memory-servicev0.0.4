import { useState, useCallback, useRef } from 'react'
import { nlpApi, NLPStreamEvent, NLPProcessResponse } from '../api/nlp'

export interface StreamState {
  phase: string | null
  entities: Array<{ entity: string; type: string }>
  keywords: Array<{ keyword: string; score: number }>
  relations: Array<{ subject: string; relation: string; object: string }>
  result: NLPProcessResponse | null
  error: string | null
}

export function useStream() {
  const [streaming, setStreaming] = useState(false)
  const [state, setState] = useState<StreamState>({
    phase: null,
    entities: [],
    keywords: [],
    relations: [],
    result: null,
    error: null,
  })

  const abortControllerRef = useRef<AbortController | null>(null)

  const reset = useCallback(() => {
    setState({
      phase: null,
      entities: [],
      keywords: [],
      relations: [],
      result: null,
      error: null,
    })
  }, [])

  const nlp = useCallback(async (
    text: string,
    options?: {
      memType?: string
      extractRelations?: boolean
    },
    handlers?: {
      onPhase?: (name: string, data: Record<string, unknown>) => void
      onEntity?: (entity: string, type: string) => void
      onKeyword?: (keyword: string, score: number) => void
      onRelation?: (subject: string, relation: string, object: string) => void
      onResult?: (result: NLPProcessResponse) => void
      onError?: (detail: string) => void
    }
  ): Promise<NLPProcessResponse | null> => {
    setStreaming(true)
    setState({
      phase: null,
      entities: [],
      keywords: [],
      relations: [],
      result: null,
      error: null,
    })

    abortControllerRef.current = new AbortController()

    try {
      const result = await nlpApi.stream(
        text,
        options ?? {},
        {
          onPhase: (name, data) => {
            setState(prev => ({ ...prev, phase: name }))
            handlers?.onPhase?.(name, data)
          },
          onEntity: (entity, type) => {
            setState(prev => ({
              ...prev,
              entities: [...prev.entities, { entity, type }],
            }))
            handlers?.onEntity?.(entity, type)
          },
          onKeyword: (keyword, score) => {
            setState(prev => ({
              ...prev,
              keywords: [...prev.keywords, { keyword, score }],
            }))
            handlers?.onKeyword?.(keyword, score)
          },
          onRelation: (subject, relation, object) => {
            setState(prev => ({
              ...prev,
              relations: [...prev.relations, { subject, relation, object }],
            }))
            handlers?.onRelation?.(subject, relation, object)
          },
          onResult: (result) => {
            setState(prev => ({ ...prev, result }))
            handlers?.onResult?.(result)
          },
          onError: (detail) => {
            setState(prev => ({ ...prev, error: detail }))
            handlers?.onError?.(detail)
          },
        }
      )

      setStreaming(false)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : '流式处理失败'
      setState(prev => ({ ...prev, error: message }))
      setStreaming(false)
      return null
    }
  }, [])

  const stop = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }
    setStreaming(false)
  }, [])

  return {
    streaming,
    state,
    reset,
    nlp,
    stop,
  }
}
