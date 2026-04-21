import { useState } from 'react'
import { useNLP } from '../hooks/useNLP'
import { useStream } from '../hooks/useStream'

interface NLPPanelProps {
  onMemCubeGenerated?: (memcubes: Array<{
    mem_id: string
    type: string
    content: {
      original_text: string
      entities: string[]
      entity_types: Record<string, string>
      relations: string[]
      keywords: string[]
    }
  }>) => void
}

export function NLPPanel({ onMemCubeGenerated }: NLPPanelProps) {
  const [inputText, setInputText] = useState('')
  const [activeTab, setActiveTab] = useState<'process' | 'query' | 'chunk'>('process')
  const [queryText, setQueryText] = useState('')
  const [chunkText, setChunkText] = useState('')
  const [chunkResult, setChunkResult] = useState<{ text: string; start: number; end: number; score: number }[]>([])
  const [queryResult, setQueryResult] = useState<{
    original: string
    entities: string[]
    actions: string[]
    time_range: { type: string; value: number; match?: string } | null
    rewritten: string
    filters: Record<string, unknown>
  } | null>(null)

  const { processing, error, process, query, chunk, health } = useNLP()
  const { streaming, state: streamState, nlp, reset } = useStream()

  const handleProcess = async () => {
    if (!inputText.trim()) return
    const result = await process(inputText)
    if (result && onMemCubeGenerated) {
      onMemCubeGenerated(result.memcubes)
    }
  }

  const handleStreamProcess = async () => {
    if (!inputText.trim()) return
    reset()
    const result = await nlp(inputText, {}, {
      onPhase: (name, data) => {
        console.log('Phase:', name, data)
      },
      onEntity: (entity, type) => {
        console.log('Entity:', entity, type)
      },
      onKeyword: (keyword, score) => {
        console.log('Keyword:', keyword, score)
      },
      onResult: (result) => {
        if (onMemCubeGenerated) {
          onMemCubeGenerated(result.memcubes)
        }
      },
    })
    if (result && onMemCubeGenerated) {
      onMemCubeGenerated(result.memcubes)
    }
  }

  const handleQuery = async () => {
    if (!queryText.trim()) return
    const result = await query(queryText)
    if (result) {
      setQueryResult(result)
    }
  }

  const handleChunk = async () => {
    if (!chunkText.trim()) return
    const result = await chunk(chunkText)
    if (result) {
      setChunkResult(result.chunks)
    }
  }

  return (
    <div className="nlp-panel">
      <h3>NLP 处理面板</h3>

      <div className="nlp-tabs">
        <button
          className={activeTab === 'process' ? 'active' : ''}
          onClick={() => setActiveTab('process')}
        >
          结构化处理
        </button>
        <button
          className={activeTab === 'query' ? 'active' : ''}
          onClick={() => setActiveTab('query')}
        >
          查询处理
        </button>
        <button
          className={activeTab === 'chunk' ? 'active' : ''}
          onClick={() => setActiveTab('chunk')}
        >
          语义分块
        </button>
      </div>

      {activeTab === 'process' && (
        <div className="nlp-tab-content">
          <textarea
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="输入文本进行 NLP 处理..."
            rows={4}
          />
          <div className="nlp-actions">
            <button onClick={handleProcess} disabled={processing || !inputText.trim()}>
              {processing ? '处理中...' : '处理'}
            </button>
            <button onClick={handleStreamProcess} disabled={streaming || !inputText.trim()}>
              {streaming ? '流式处理中...' : '流式处理'}
            </button>
          </div>

          {streamState.result && (
            <div className="nlp-result">
              <h4>处理结果</h4>
              <p>生成 {streamState.result.chunk_count} 个块</p>
              <p>提取 {streamState.result.total_entities} 个实体</p>
              <p>提取 {streamState.result.total_keywords} 个关键词</p>
            </div>
          )}

          {streamState.entities.length > 0 && (
            <div className="nlp-entities">
              <h4>实体列表</h4>
              <ul>
                {streamState.entities.map((e, i) => (
                  <li key={i}>
                    <span className="entity-name">{e.entity}</span>
                    <span className="entity-type">{e.type}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {streamState.keywords.length > 0 && (
            <div className="nlp-keywords">
              <h4>关键词列表</h4>
              <ul>
                {streamState.keywords.map((k, i) => (
                  <li key={i}>
                    <span>{k.keyword}</span>
                    <span className="score">{k.score.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {streamState.relations.length > 0 && (
            <div className="nlp-relations">
              <h4>关系列表</h4>
              <ul>
                {streamState.relations.map((r, i) => (
                  <li key={i}>
                    {r.subject} → {r.relation} → {r.object}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {activeTab === 'query' && (
        <div className="nlp-tab-content">
          <textarea
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            placeholder="输入查询进行 NLP 分析..."
            rows={4}
          />
          <button onClick={handleQuery} disabled={processing || !queryText.trim()}>
            {processing ? '分析中...' : '分析查询'}
          </button>

          {queryResult && (
            <div className="query-result">
              <h4>查询分析结果</h4>
              
              <div className="query-section">
                <label>原始查询:</label>
                <p>{queryResult.original}</p>
              </div>

              <div className="query-section">
                <label>重写后的查询:</label>
                <p>{queryResult.rewritten}</p>
              </div>

              {queryResult.entities.length > 0 && (
                <div className="query-section">
                  <label>提取的实体 ({queryResult.entities.length}):</label>
                  <div className="entity-list">
                    {queryResult.entities.map((e, i) => (
                      <span key={i} className="entity-tag">{e}</span>
                    ))}
                  </div>
                </div>
              )}

              {queryResult.actions.length > 0 && (
                <div className="query-section">
                  <label>动作 ({queryResult.actions.length}):</label>
                  <div className="action-list">
                    {queryResult.actions.map((a, i) => (
                      <span key={i} className="action-tag">{a}</span>
                    ))}
                  </div>
                </div>
              )}

              {queryResult.time_range && (
                <div className="query-section">
                  <label>时间范围:</label>
                  <p>类型：{queryResult.time_range.type} | 值：{queryResult.time_range.value} {queryResult.time_range.match ? `(${queryResult.time_range.match})` : ''}</p>
                </div>
              )}

              {Object.keys(queryResult.filters).length > 0 && (
                <div className="query-section">
                  <label>构建的过滤器:</label>
                  <pre className="filter-json">{JSON.stringify(queryResult.filters, null, 2)}</pre>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === 'chunk' && (
        <div className="nlp-tab-content">
          <textarea
            value={chunkText}
            onChange={(e) => setChunkText(e.target.value)}
            placeholder="输入长文本进行语义分块..."
            rows={4}
          />
          <button onClick={handleChunk} disabled={processing || !chunkText.trim()}>
            {processing ? '分块中...' : '分块'}
          </button>

          {chunkResult.length > 0 && (
            <div className="chunk-result">
              <h4>分块结果 ({chunkResult.length} 个块)</h4>
              {chunkResult.map((c, i) => (
                <div key={i} className="chunk-item">
                  <div className="chunk-header">
                    <span className="chunk-index">块 #{i + 1}</span>
                    <span className="chunk-score">质量评分：{c.score.toFixed(2)}</span>
                  </div>
                  <p className="chunk-text">{c.text}</p>
                  <span className="chunk-meta">
                    位置：{c.start}-{c.end} (长度：{c.end - c.start})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {error && <div className="nlp-error">{error}</div>}
    </div>
  )
}
