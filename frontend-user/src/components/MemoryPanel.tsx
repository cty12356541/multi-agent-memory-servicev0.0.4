import { useState, useMemo } from 'react'
import { useMemCube } from '../hooks/useMemCube'
import type { MemCube } from '../api/memcube'

interface MemoryPanelProps {
  initialMemcubes?: MemCube[]
}

export function MemoryPanel({ initialMemcubes = [] }: MemoryPanelProps) {
  const [queryText, setQueryText] = useState('')
  const [memcubes, setMemcubes] = useState<MemCube[]>(initialMemcubes)
  const [selectedMemCube, setSelectedMemCube] = useState<MemCube | null>(null)
  const [filterType, setFilterType] = useState<string>('all')
  const [filterSensitivity, setFilterSensitivity] = useState<string>('all')

  const { loading, error, recall, store, remove } = useMemCube()

  const handleRecall = async () => {
    if (!queryText.trim()) return
    const result = await recall(queryText)
    if (result) {
      setMemcubes(result.memcubes)
    }
  }

  const handleStore = async (memcube: MemCube) => {
    const memId = await store(memcube)
    if (memId) {
      setMemcubes((prev) => [...prev, { ...memcube, mem_id: memId }])
    }
  }

  const handleDelete = async (memId: string) => {
    const success = await remove(memId)
    if (success) {
      setMemcubes((prev) => prev.filter((m) => m.mem_id !== memId))
      if (selectedMemCube?.mem_id === memId) {
        setSelectedMemCube(null)
      }
    }
  }

  const getSensitivityColor = (sensitivity: string) => {
    switch (sensitivity) {
      case 'PII_L1':
        return '#ef4444'
      case 'PII_L2':
        return '#f97316'
      case 'PII_L3':
        return '#22c55e'
      default:
        return '#6b7280'
    }
  }

  const getTypeLabel = (type: string) => {
    switch (type) {
      case 'parameter':
        return '参数'
      case 'event':
        return '事件'
      case 'preference':
        return '偏好'
      case 'knowledge':
        return '知识'
      default:
        return type
    }
  }

  const filteredMemcubes = useMemo(() => {
    return memcubes.filter((mc) => {
      const typeMatch = filterType === 'all' || mc.type === filterType
      const sensitivityMatch = filterSensitivity === 'all' || mc.sensitivity === filterSensitivity
      return typeMatch && sensitivityMatch
    })
  }, [memcubes, filterType, filterSensitivity])

  const stats = useMemo(() => {
    const total = memcubes.length
    const byType = memcubes.reduce((acc, mc) => {
      acc[mc.type] = (acc[mc.type] || 0) + 1
      return acc
    }, {} as Record<string, number>)
    const bySensitivity = memcubes.reduce((acc, mc) => {
      acc[mc.sensitivity] = (acc[mc.sensitivity] || 0) + 1
      return acc
    }, {} as Record<string, number>)
    const totalEntities = memcubes.reduce((sum, mc) => sum + mc.content.entities.length, 0)
    const totalKeywords = memcubes.reduce((sum, mc) => sum + mc.content.keywords.length, 0)

    return { total, byType, bySensitivity, totalEntities, totalKeywords }
  }, [memcubes])

  return (
    <div className="memory-panel">
      <h3>记忆面板 (MemCube)</h3>

      <div className="memory-stats">
        <div className="stat-card">
          <span className="stat-value">{stats.total}</span>
          <span className="stat-label">总记忆数</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{stats.totalEntities}</span>
          <span className="stat-label">总实体数</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{stats.totalKeywords}</span>
          <span className="stat-label">总关键词数</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{Object.keys(stats.byType).length}</span>
          <span className="stat-label">记忆类型</span>
        </div>
      </div>

      <div className="memory-filters">
        <div className="filter-group">
          <label>按类型筛选:</label>
          <select value={filterType} onChange={(e) => setFilterType(e.target.value)}>
            <option value="all">全部</option>
            <option value="parameter">参数</option>
            <option value="event">事件</option>
            <option value="preference">偏好</option>
            <option value="knowledge">知识</option>
          </select>
        </div>
        <div className="filter-group">
          <label>按敏感度筛选:</label>
          <select value={filterSensitivity} onChange={(e) => setFilterSensitivity(e.target.value)}>
            <option value="all">全部</option>
            <option value="PII_L1">PII_L1 (高)</option>
            <option value="PII_L2">PII_L2 (中)</option>
            <option value="PII_L3">PII_L3 (低)</option>
          </select>
        </div>
      </div>

      <div className="memory-search">
        <input
          value={queryText}
          onChange={(e) => setQueryText(e.target.value)}
          placeholder="输入查询检索记忆..."
        />
        <button onClick={handleRecall} disabled={loading || !queryText.trim()}>
          {loading ? '检索中...' : '检索'}
        </button>
      </div>

      <div className="memory-list">
        <h4>记忆列表 ({filteredMemcubes.length} / {stats.total})</h4>
        {filteredMemcubes.length === 0 ? (
          <p className="empty-hint">暂无记忆，请先通过 NLP 处理生成。</p>
        ) : (
          filteredMemcubes.map((mc) => (
            <div
              key={mc.mem_id}
              className={`memory-item ${selectedMemCube?.mem_id === mc.mem_id ? 'selected' : ''}`}
              onClick={() => setSelectedMemCube(mc)}
            >
              <div className="memory-item-header">
                <span className="memory-id">{mc.mem_id}</span>
                <span
                  className="memory-type"
                  style={{ color: getSensitivityColor(mc.sensitivity) }}
                >
                  {getTypeLabel(mc.type)}
                </span>
              </div>
              <p className="memory-preview">
                {mc.content.original_text.slice(0, 100)}
                {mc.content.original_text.length > 100 ? '...' : ''}
              </p>
              <div className="memory-meta">
                <span className="entity-count">
                  {mc.content.entities.length} 个实体
                </span>
                <span className="keyword-count">
                  {mc.content.keywords.length} 个关键词
                </span>
                <button
                  className="delete-btn"
                  onClick={(e) => {
                    e.stopPropagation()
                    handleDelete(mc.mem_id)
                  }}
                >
                  删除
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {selectedMemCube && (
        <div className="memory-detail">
          <h4>记忆详情</h4>
          <div className="detail-section">
            <label>ID:</label>
            <span>{selectedMemCube.mem_id}</span>
          </div>
          <div className="detail-section">
            <label>类型:</label>
            <span>{getTypeLabel(selectedMemCube.type)}</span>
          </div>
          <div className="detail-section">
            <label>敏感度:</label>
            <span style={{ color: getSensitivityColor(selectedMemCube.sensitivity) }}>
              {selectedMemCube.sensitivity}
            </span>
          </div>
          <div className="detail-section">
            <label>原文:</label>
            <p className="detail-text">{selectedMemCube.content.original_text}</p>
          </div>
          <div className="detail-section">
            <label>实体列表:</label>
            <ul className="entity-list">
              {selectedMemCube.content.entities.map((e, i) => (
                <li key={i}>
                  <span>{e}</span>
                  <span className="entity-type-detail">
                    {selectedMemCube.content.entity_types[e]}
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div className="detail-section">
            <label>关键词:</label>
            <div className="keyword-list">
              {selectedMemCube.content.keywords.map((k, i) => (
                <span key={i} className="keyword-tag">
                  {k}
                </span>
              ))}
            </div>
          </div>
          {selectedMemCube.content.relations.length > 0 && (
            <div className="detail-section">
              <label>关系:</label>
              <ul className="relation-list">
                {selectedMemCube.content.relations.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}
          {selectedMemCube.content.temporal && (
            <div className="detail-section">
              <label>时间:</label>
              <span>{selectedMemCube.content.temporal}</span>
            </div>
          )}
        </div>
      )}

      {error && <div className="memory-error">{error}</div>}
    </div>
  )
}
