import { useState, useRef, useEffect } from 'react'
import './App.css'
import { api } from './api'
import { NLPPanel } from './components/NLPPanel'
import { MemoryPanel } from './components/MemoryPanel'
import type { MemCube } from './api/memcube'
import type { NLPStreamEvent } from './api/nlp'

type Message = {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  type: 'text' | 'nlp' | 'memcube' | 'error'
  timestamp: number
  metadata?: {
    entities?: Array<{ entity: string; type: string }>
    keywords?: Array<{ keyword: string; score: number }>
    relations?: Array<{ subject: string; relation: string; object: string }>
    memcubes?: MemCube[]
    queryAnalysis?: {
      original: string
      entities: string[]
      actions: string[]
      time_range: { type: string; value: number; match?: string } | null
      rewritten: string
      filters: Record<string, unknown>
    }
  }
}

function App() {
  const [activeTab, setActiveTab] = useState<'chat' | 'nlp' | 'memory'>('chat')
  const [messages, setMessages] = useState<Message[]>([])
  const [inputText, setInputText] = useState('')
  const [processing, setProcessing] = useState(false)
  const [generatedMemcubes, setGeneratedMemcubes] = useState<MemCube[]>([])
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const handleSendMessage = async (text: string, mode: 'chat' | 'nlp' | 'query' = 'chat') => {
    if (!text.trim() || processing) return

    const userMessage: Message = {
      id: `msg-${Date.now()}`,
      role: 'user',
      content: text,
      type: 'text',
      timestamp: Date.now(),
    }

    setMessages((prev) => [...prev, userMessage])
    setInputText('')
    setProcessing(true)

    try {
      if (mode === 'nlp') {
        // NLP 结构化处理
        const { nlpApi } = await import('./api')
        const result = await nlpApi.process(text)

        const assistantMessage: Message = {
          id: `msg-${Date.now() + 1}`,
          role: 'assistant',
          content: `已处理文本，生成 ${result.chunk_count} 个块，提取 ${result.total_entities} 个实体和 ${result.total_keywords} 个关键词。`,
          type: 'nlp',
          timestamp: Date.now(),
          metadata: {
            entities: result.memcubes.flatMap(mc =>
              mc.content.entities.map((e, i) => ({
                entity: e,
                type: mc.content.entity_types[e] || 'unknown',
              }))
            ),
            keywords: result.memcubes.flatMap(mc =>
              mc.content.keywords.map((k, i) => ({ keyword: k, score: 1.0 }))
            ),
            memcubes: result.memcubes,
          },
        }
        setMessages((prev) => [...prev, assistantMessage])
        if (result.memcubes) {
          setGeneratedMemcubes((prev) => [...prev, ...result.memcubes])
        }
      } else if (mode === 'query') {
        // NLP 查询分析
        const { nlpApi } = await import('./api')
        const result = await nlpApi.query(text)

        const assistantMessage: Message = {
          id: `msg-${Date.now() + 1}`,
          role: 'assistant',
          content: `查询分析完成：提取 ${result.entities.length} 个实体，${result.actions.length} 个动作。`,
          type: 'nlp',
          timestamp: Date.now(),
          metadata: {
            queryAnalysis: result,
          },
        }
        setMessages((prev) => [...prev, assistantMessage])
      } else {
        // 普通聊天模式：先 NLP 处理，然后检索记忆
        const { nlpApi, memcubeApi } = await import('./api')

        // 第一步：NLP 处理
        const nlpResult = await nlpApi.process(text)
        setMessages((prev) => [...prev, {
          id: `msg-${Date.now() + 1}`,
          role: 'system',
          content: `NLP 处理完成：生成 ${nlpResult.chunk_count} 个块，提取 ${nlpResult.total_entities} 个实体。`,
          type: 'nlp',
          timestamp: Date.now(),
          metadata: {
            entities: nlpResult.memcubes.flatMap(mc =>
              mc.content.entities.map((e, i) => ({
                entity: e,
                type: mc.content.entity_types[e] || 'unknown',
              }))
            ),
            memcubes: nlpResult.memcubes,
          },
        }])

        // 第二步：检索相关记忆
        const recallResult = await memcubeApi.recall(text, { limit: 5 })
        if (recallResult.memcubes.length > 0) {
          setMessages((prev) => [...prev, {
            id: `msg-${Date.now() + 2}`,
            role: 'assistant',
            content: `找到 ${recallResult.total} 条相关记忆：\n\n` +
              recallResult.memcubes.map((mc, i) =>
                `**${i + 1}.** ${mc.content.original_text}\n` +
                `   实体：${mc.content.entities.join(', ')}\n` +
                `   关键词：${mc.content.keywords.join(', ')}`
              ).join('\n\n'),
            type: 'memcube',
            timestamp: Date.now(),
            metadata: {
              memcubes: recallResult.memcubes,
            },
          }])
        } else {
          setMessages((prev) => [...prev, {
            id: `msg-${Date.now() + 2}`,
            role: 'assistant',
            content: '未找到相关记忆。这是新信息，是否要保存到记忆中？',
            type: 'text',
            timestamp: Date.now(),
          }])
        }

        if (nlpResult.memcubes) {
          setGeneratedMemcubes((prev) => [...prev, ...nlpResult.memcubes])
        }
      }
    } catch (error) {
      const errorMessage: Message = {
        id: `msg-${Date.now() + 1}`,
        role: 'system',
        content: `处理失败：${error instanceof Error ? error.message : '未知错误'}`,
        type: 'error',
        timestamp: Date.now(),
      }
      setMessages((prev) => [...prev, errorMessage])
    } finally {
      setProcessing(false)
    }
  }

  const handleSaveMemCube = async (memcube: MemCube) => {
    try {
      const { memcubeApi } = await import('./api')
      const result = await memcubeApi.store(memcube)
      setMessages((prev) => [...prev, {
        id: `msg-${Date.now()}`,
        role: 'system',
        content: `MemCube 已保存：${result.mem_id}`,
        type: 'text',
        timestamp: Date.now(),
      }])
      setGeneratedMemcubes((prev) => [...prev, { ...memcube, mem_id: result.mem_id }])
    } catch (error) {
      setMessages((prev) => [...prev, {
        id: `msg-${Date.now()}`,
        role: 'system',
        content: `保存失败：${error instanceof Error ? error.message : '未知错误'}`,
        type: 'error',
        timestamp: Date.now(),
      }])
    }
  }

  return (
    <div className="app-container">
      <header className="app-header">
        <h1>Multi-Agent Memory Service v0.0.4</h1>
        <nav className="tab-nav">
          <button
            className={activeTab === 'chat' ? 'active' : ''}
            onClick={() => setActiveTab('chat')}
          >
            智能对话
          </button>
          <button
            className={activeTab === 'nlp' ? 'active' : ''}
            onClick={() => setActiveTab('nlp')}
          >
            NLP 处理
          </button>
          <button
            className={activeTab === 'memory' ? 'active' : ''}
            onClick={() => setActiveTab('memory')}
          >
            记忆管理
          </button>
        </nav>
      </header>

      <main className="app-main">
        {activeTab === 'chat' ? (
          <div className="chat-interface">
            <div className="chat-messages">
              {messages.length === 0 ? (
                <div className="chat-welcome">
                  <h2>欢迎使用 NLP 驱动的智能对话系统</h2>
                  <p>我可以帮你：</p>
                  <ul>
                    <li>分析文本，提取实体、关键词和关系</li>
                    <li>检索相关记忆，提供上下文</li>
                    <li>保存新信息到结构化记忆中</li>
                  </ul>
                  <div className="chat-modes">
                    <h3>对话模式说明：</h3>
                    <div className="mode-card">
                      <strong>普通对话</strong>
                      <p>自动进行 NLP 处理并检索记忆</p>
                    </div>
                    <div className="mode-card">
                      <strong>NLP 分析</strong>
                      <p>发送前选择仅分析文本结构</p>
                    </div>
                    <div className="mode-card">
                      <strong>查询分析</strong>
                      <p>分析查询意图，提取实体和时间</p>
                    </div>
                  </div>
                </div>
              ) : (
                messages.map((message) => (
                  <div
                    key={message.id}
                    className={`message ${message.role} ${message.type}`}
                  >
                    <div className="message-header">
                      <span className="message-role">
                        {message.role === 'user' ? '你' :
                         message.role === 'system' ? '系统' : '助手'}
                      </span>
                      <span className="message-time">
                        {new Date(message.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <div className="message-content">
                      {message.type === 'nlp' && message.metadata?.entities && (
                        <div className="nlp-metadata">
                          <div className="entity-list">
                            <strong>实体:</strong>
                            {message.metadata.entities.map((e, i) => (
                              <span key={i} className="entity-tag">
                                {e.entity} ({e.type})
                              </span>
                            ))}
                          </div>
                          {message.metadata.keywords && (
                            <div className="keyword-list">
                              <strong>关键词:</strong>
                              {message.metadata.keywords.map((k, i) => (
                                <span key={i} className="keyword-tag">
                                  {k.keyword} ({k.score.toFixed(2)})
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {message.type === 'memcube' && message.metadata?.memcubes && (
                        <div className="memcube-preview">
                          {message.metadata.memcubes.map((mc, i) => (
                            <div key={i} className="memcube-card">
                              <p>{mc.content.original_text}</p>
                              <div className="memcube-meta">
                                <span>类型：{mc.type}</span>
                                <span>实体：{mc.content.entities.length}</span>
                                <span>关键词：{mc.content.keywords.length}</span>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}

                      <p className="message-text">{message.content}</p>

                      {message.type === 'nlp' && message.metadata?.queryAnalysis && (
                        <div className="query-analysis">
                          <h4>查询分析结果</h4>
                          <div className="analysis-section">
                            <label>原始查询:</label>
                            <code>{message.metadata.queryAnalysis.original}</code>
                          </div>
                          <div className="analysis-section">
                            <label>重写后:</label>
                            <code>{message.metadata.queryAnalysis.rewritten}</code>
                          </div>
                          {message.metadata.queryAnalysis.entities.length > 0 && (
                            <div className="analysis-section">
                              <label>实体:</label>
                              <div className="tag-list">
                                {message.metadata.queryAnalysis.entities.map((e, i) => (
                                  <span key={i} className="tag">{e}</span>
                                ))}
                              </div>
                            </div>
                          )}
                          {message.metadata.queryAnalysis.time_range && (
                            <div className="analysis-section">
                              <label>时间范围:</label>
                              <span>
                                {message.metadata.queryAnalysis.time_range.type}: {message.metadata.queryAnalysis.time_range.value}
                              </span>
                            </div>
                          )}
                        </div>
                      )}

                      {message.type === 'nlp' && message.metadata?.memcubes && (
                        <div className="memcube-actions">
                          {message.metadata.memcubes.map((mc, i) => (
                            <button
                              key={i}
                              className="save-btn"
                              onClick={() => handleSaveMemCube(mc)}
                            >
                              保存 MemCube #{i + 1}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
              <div ref={messagesEndRef} />
            </div>

            <div className="chat-input-area">
              <div className="mode-selector">
                <label>
                  <input
                    type="radio"
                    value="chat"
                    name="mode"
                    defaultChecked
                  />
                  普通对话
                </label>
                <label>
                  <input
                    type="radio"
                    value="nlp"
                    name="mode"
                  />
                  NLP 分析
                </label>
                <label>
                  <input
                    type="radio"
                    value="query"
                    name="mode"
                  />
                  查询分析
                </label>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  const mode = (document.querySelector('input[name="mode"]:checked') as HTMLInputElement)?.value as 'chat' | 'nlp' | 'query'
                  handleSendMessage(inputText, mode)
                }}
              >
                <textarea
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder="输入消息..."
                  rows={3}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      const mode = (document.querySelector('input[name="mode"]:checked') as HTMLInputElement)?.value as 'chat' | 'nlp' | 'query'
                      handleSendMessage(inputText, mode)
                    }
                  }}
                />
                <button type="submit" disabled={processing || !inputText.trim()}>
                  {processing ? '处理中...' : '发送'}
                </button>
              </form>
            </div>
          </div>
        ) : activeTab === 'nlp' ? (
          <NLPPanel onMemCubeGenerated={setGeneratedMemcubes} />
        ) : (
          <MemoryPanel initialMemcubes={generatedMemcubes} />
        )}
      </main>
    </div>
  )
}

export default App
