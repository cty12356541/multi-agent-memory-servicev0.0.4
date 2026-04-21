import { useState, useCallback } from 'react'
import { nlpApi, NLPProcessResponse, NLPQueryResponse, NLPChunkResponse, NLPHealthResponse } from '../api/nlp'

export function useNLP() {
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const process = useCallback(async (
    text: string,
    options?: {
      memType?: string
      extractRelations?: boolean
    }
  ): Promise<NLPProcessResponse | null> => {
    setProcessing(true)
    setError(null)
    try {
      const result = await nlpApi.process(text, options)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : 'NLP 处理失败'
      setError(message)
      return null
    } finally {
      setProcessing(false)
    }
  }, [])

  const query = useCallback(async (
    queryText: string
  ): Promise<NLPQueryResponse | null> => {
    setProcessing(true)
    setError(null)
    try {
      const result = await nlpApi.query(queryText)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : '查询处理失败'
      setError(message)
      return null
    } finally {
      setProcessing(false)
    }
  }, [])

  const chunk = useCallback(async (
    text: string,
    options?: {
      chunkSize?: number
      chunkOverlap?: number
      minChunkSize?: number
      maxChunkSize?: number
    }
  ): Promise<NLPChunkResponse | null> => {
    setProcessing(true)
    setError(null)
    try {
      const result = await nlpApi.chunk(text, options)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : '分块处理失败'
      setError(message)
      return null
    } finally {
      setProcessing(false)
    }
  }, [])

  const health = useCallback(async (): Promise<NLPHealthResponse | null> => {
    try {
      const result = await nlpApi.health()
      return result
    } catch (err) {
      return null
    }
  }, [])

  return {
    processing,
    error,
    process,
    query,
    chunk,
    health,
  }
}
