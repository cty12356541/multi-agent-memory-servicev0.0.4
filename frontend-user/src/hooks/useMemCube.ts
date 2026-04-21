import { useState, useCallback } from 'react'
import { memcubeApi, MemCube, MemCubeRecallResponse } from '../api/memcube'

export function useMemCube() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const store = useCallback(async (
    memcube: MemCube,
    options?: {
      namespace?: string
      agent_id?: string
      token?: string
    }
  ): Promise<string | null> => {
    setLoading(true)
    setError(null)
    try {
      const result = await memcubeApi.store(memcube, options)
      return result.mem_id
    } catch (err) {
      const message = err instanceof Error ? err.message : '存储失败'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const recall = useCallback(async (
    query: string,
    options?: {
      filters?: Record<string, unknown>
      limit?: number
      namespace?: string
      agent_id?: string
      token?: string
    }
  ): Promise<MemCubeRecallResponse | null> => {
    setLoading(true)
    setError(null)
    try {
      const result = await memcubeApi.recall(query, options)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : '检索失败'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const get = useCallback(async (
    memId: string,
    options?: {
      namespace?: string
      token?: string
    }
  ): Promise<MemCube | null> => {
    setLoading(true)
    setError(null)
    try {
      const result = await memcubeApi.get(memId, options)
      return result.memcube
    } catch (err) {
      const message = err instanceof Error ? err.message : '获取失败'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const remove = useCallback(async (
    memId: string,
    options?: {
      namespace?: string
      token?: string
    }
  ): Promise<boolean> => {
    setLoading(true)
    setError(null)
    try {
      await memcubeApi.delete(memId, options)
      return true
    } catch (err) {
      const message = err instanceof Error ? err.message : '删除失败'
      setError(message)
      return false
    } finally {
      setLoading(false)
    }
  }, [])

  const write = useCallback(async (
    text: string,
    options?: {
      memType?: string
      namespace?: string
      agent_id?: string
      token?: string
    }
  ): Promise<{ block_id: string } | null> => {
    setLoading(true)
    setError(null)
    try {
      const result = await memcubeApi.write(text, options)
      return { block_id: result.block_id }
    } catch (err) {
      const message = err instanceof Error ? err.message : '写入失败'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const read = useCallback(async (
    query: string,
    options?: {
      filters?: Record<string, unknown>
      limit?: number
      namespace?: string
      agent_id?: string
      token?: string
    }
  ): Promise<MemCubeRecallResponse | null> => {
    setLoading(true)
    setError(null)
    try {
      const result = await memcubeApi.read(query, options)
      return result
    } catch (err) {
      const message = err instanceof Error ? err.message : '读取失败'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  return {
    loading,
    error,
    store,
    recall,
    get,
    remove,
    write,
    read,
  }
}
