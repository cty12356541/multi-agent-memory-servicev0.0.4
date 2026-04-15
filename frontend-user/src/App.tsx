import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import './App.css'
import { api, isAccessTokenExpiredError, type MemoryResponse } from './api'

const requestTypeLabels: Record<string, string> = {
  query: '查询',
  write: '写入',
  summarize: '总结',
  promote: '晋升',
  mixed: '混合',
  unknown: '未知',
  idle: '待执行',
}

const stageLabels: Record<string, string> = {
  request_accepted: '请求已接收',
  interpret_start: '意图解析开始',
  interpret: '意图解析',
  interpret_done: '意图解析完成',
  recall_start: '记忆召回开始',
  recall: '记忆召回',
  recall_done: '记忆召回完成',
  rerank: '结果重排',
  write_start: '写入执行开始',
  write: '写入执行',
  write_done: '写入执行完成',
  promote: '知识晋升',
  compose_start: '答案生成开始',
  format: '结果格式化',
  compose_done: '答案生成完成',
  connecting: '建立连接中',
  stream_done: '流式完成',
  stream_failed: '流式失败',
  fallback_sync: '已回退同步请求',
}

const memoryTypeLabels: Record<string, string> = {
  short_term: '短期记忆',
  mid_term_log: '中期日志',
  long_term_vector: '向量知识',
  long_term_relational: '规范事实',
  long_term_graph: '关系图谱',
  promotion: '知识晋升',
}

function labelRequestType(value?: string) {
  return requestTypeLabels[value || 'unknown'] || value || '未知'
}

function labelStage(value: string) {
  return stageLabels[value] || value
}

function labelMemoryType(value: string) {
  return memoryTypeLabels[value] || value
}

function App() {
  const [mode, setMode] = useState<'login' | 'register'>('register')
  const [authForm, setAuthForm] = useState({
    username: 'demo-user',
    email: 'demo-user@example.com',
    password: 'demo12345',
  })
  const [token, setToken] = useState(() => localStorage.getItem('memory-user-token') ?? '')
  const [refreshToken, setRefreshToken] = useState(
    () => localStorage.getItem('memory-user-refresh-token') ?? '',
  )
  const tokenRef = useRef(token)
  const refreshTokenRef = useRef(refreshToken)
  const [username, setUsername] = useState(() => localStorage.getItem('memory-user-name') ?? '')
  const [requestText, setRequestText] = useState('')
  const [workspaceId, setWorkspaceId] = useState('产品研发组')
  const [sessionId, setSessionId] = useState('中文问答会话-001')
  const [writeBack, setWriteBack] = useState(true)
  const [dryRun, setDryRun] = useState(false)
  const [loading, setLoading] = useState(false)
  const [streamingActive, setStreamingActive] = useState(false)
  const [streamPhase, setStreamPhase] = useState('idle')
  const [error, setError] = useState('')
  const [messages, setMessages] = useState<
    Array<{
      id: string
      role: 'user' | 'assistant'
      content: string
      response?: MemoryResponse
      streaming?: boolean
    }>
  >([])
  
  // 分页相关状态
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const messagesPerPage = pageSize

  useEffect(() => {
    tokenRef.current = token
  }, [token])
  useEffect(() => {
    refreshTokenRef.current = refreshToken
  }, [refreshToken])

  function applySessionTokens(access: string, refresh: string) {
    tokenRef.current = access
    refreshTokenRef.current = refresh
    localStorage.setItem('memory-user-token', access)
    localStorage.setItem('memory-user-refresh-token', refresh)
    setToken(access)
    setRefreshToken(refresh)
  }

  function clearSession() {
    tokenRef.current = ''
    refreshTokenRef.current = ''
    setToken('')
    setRefreshToken('')
    setUsername('')
    localStorage.removeItem('memory-user-token')
    localStorage.removeItem('memory-user-refresh-token')
    localStorage.removeItem('memory-user-name')
  }

  async function withAccessToken<T>(fn: (access: string) => Promise<T>): Promise<T> {
    let access = tokenRef.current
    try {
      return await fn(access)
    } catch (e) {
      const msg = e instanceof Error ? e.message : ''
      if (!isAccessTokenExpiredError(msg) || !refreshTokenRef.current) {
        throw e
      }
      try {
        const r = await api.refresh(refreshTokenRef.current)
        applySessionTokens(r.tokens.access_token, r.tokens.refresh_token)
        return await fn(r.tokens.access_token)
      } catch {
        clearSession()
        throw e
      }
    }
  }

  const selectedResponse = useMemo(() => {
    const lastAssistant = [...messages].reverse().find((item) => item.role === 'assistant')
    return lastAssistant?.response ?? null
  }, [messages])
  const latestAssistantContent = useMemo(() => {
    const lastAssistant = [...messages].reverse().find((item) => item.role === 'assistant')
    return lastAssistant?.content ?? ''
  }, [messages])

  // 分页计算
  const totalPages = Math.ceil(messages.length / messagesPerPage)
  const paginatedMessages = useMemo(() => {
    const startIndex = (currentPage - 1) * messagesPerPage
    return messages.slice(startIndex, startIndex + messagesPerPage)
  }, [messages, currentPage, messagesPerPage])

  async function handleAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      const response =
        mode === 'login'
          ? await api.login(authForm.username, authForm.password)
          : await api.register(authForm.username, authForm.email, authForm.password)
      applySessionTokens(response.tokens.access_token, response.tokens.refresh_token)
      setUsername(response.user.username)
      localStorage.setItem('memory-user-name', response.user.username)
    } catch (err) {
      setError(err instanceof Error ? err.message : '认证失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!requestText.trim()) {
      return
    }
    setLoading(true)
    setStreamingActive(true)
    setStreamPhase('connecting')
    setError('')
    const id = `msg-${Date.now()}`
    const responseId = `${id}-response`
    const prompt = requestText
    setMessages((current) => [
      ...current,
      { id, role: 'user', content: prompt },
      { id: responseId, role: 'assistant', content: '', streaming: true },
    ])

    const requestBody = {
      agent_name: username || 'web-user',
      request: prompt,
      workspace_id: workspaceId,
      session_id: sessionId,
      write_back: writeBack,
      dry_run: dryRun,
    }
    const appendToTimeline = (text: string) => {
      if (!text) return
      setMessages((current) =>
        current.map((item) =>
          item.id === responseId
            ? { ...item, content: `${item.content}${text}` }
            : item,
        ),
      )
    }

    try {
      let response: MemoryResponse
      try {
        response = await withAccessToken((access) =>
          api.chatStream(access, requestBody, {
            onEvent(event) {
              if (event.event === 'phase') {
                setStreamPhase(event.name)
                appendToTimeline(`\n[阶段] ${labelStage(event.name)}\n`)
                return
              }
              if (event.event === 'log') {
                appendToTimeline(`[日志] ${event.message}\n`)
                return
              }
              if (event.event === 'llm_chunk') {
                appendToTimeline(event.text)
                return
              }
              if (event.event === 'answer') {
                appendToTimeline(event.text)
                return
              }
            },
          }),
        )
      } catch (streamErr) {
        setStreamPhase('fallback_sync')
        response = await withAccessToken((access) =>
          api.chat(access, requestBody),
        )
        if (streamErr instanceof Error) {
          setError(`流式连接中断，已自动回退：${streamErr.message}`)
        }
      }

      setMessages((current) =>
        current.map((item) =>
          item.id === responseId
            ? {
                ...item,
                content: response.answer || item.content,
                response,
                streaming: false,
              }
            : item,
        ),
      )
      setStreamPhase('stream_done')
      setRequestText('')
      // 发送新消息后跳转到最后一页
      const newTotalPages = Math.ceil((messages.length + 1) / messagesPerPage)
      setCurrentPage(newTotalPages)
    } catch (err) {
      setStreamPhase('stream_failed')
      const message = err instanceof Error ? err.message : '发送失败，请稍后重试'
      setError(message)
      setMessages((current) =>
        current.map((item) =>
          item.id === responseId
            ? {
                ...item,
                content: `请求失败：${message}`,
                streaming: false,
              }
            : item,
        ),
      )
    } finally {
      setLoading(false)
      setStreamingActive(false)
    }
  }

  // 跳转到指定页
  const goToPage = (page: number) => {
    if (page >= 1 && page <= totalPages) {
      setCurrentPage(page)
    }
  }

  if (!token) {
    return (
      <main className="auth-shell">
        <section className="auth-panel">
          <div className="auth-copy">
            <span className="eyebrow">中文问答界面</span>
            <h1>统一问答访问端</h1>
          </div>
          <form className="auth-form" onSubmit={handleAuth}>
            <div className="mode-switch">
              <button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>
                注册
              </button>
              <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>
                登录
              </button>
            </div>
            <input
              placeholder="用户名"
              value={authForm.username}
              onChange={(event) => setAuthForm((current) => ({ ...current, username: event.target.value }))}
            />
            {mode === 'register' ? (
              <input
                placeholder="邮箱"
                value={authForm.email}
                onChange={(event) => setAuthForm((current) => ({ ...current, email: event.target.value }))}
              />
            ) : null}
            <input
              type="password"
              placeholder="密码"
              value={authForm.password}
              onChange={(event) => setAuthForm((current) => ({ ...current, password: event.target.value }))}
            />
            <button type="submit" disabled={loading}>
              {loading ? '处理中...' : mode === 'register' ? '创建账号并进入' : '进入用户端'}
            </button>
            {error ? <p className="error-banner">{error}</p> : null}
          </form>
        </section>
      </main>
    )
  }

  return (
    <div className="app-shell">
      <aside className="conversation-pane">
        <div className="pane-header">
          <span className="eyebrow">当前会话</span>
          <h2>{username}</h2>
          <div className="history-controls">
            <label className="page-size-selector">
              每页显示:
              <select value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}>
                <option value={5}>5</option>
                <option value={10}>10</option>
                <option value={20}>20</option>
                <option value={50}>50</option>
              </select>
            </label>
            <span className="history-count">共 {messages.length} 条消息</span>
          </div>
        </div>
        
        {/* 历史记录滑动条 */}
        <div className="history-slider-container">
          <input
            type="range"
            min="1"
            max={totalPages || 1}
            value={currentPage}
            onChange={(e) => goToPage(Number(e.target.value))}
            className="history-slider"
            disabled={totalPages <= 1}
          />
          <span className="slider-label">第 {currentPage}/{totalPages || 1} 页</span>
        </div>

        <div className="conversation-list">
          {paginatedMessages.length === 0 ? (
            <p className="muted">还没有对话，先发送一个问题。</p>
          ) : (
            paginatedMessages.map((message) => (
              <article key={message.id} className={`conversation-card ${message.role}`}>
                <strong>{message.role === 'user' ? '你' : '系统'}</strong>
                <p>{message.content || (message.streaming ? '正在生成中...' : '')}</p>
              </article>
            ))
          )}
        </div>

        {/* 分页控制 */}
        {totalPages > 1 && (
          <div className="pagination-controls">
            <button 
              className="page-btn" 
              onClick={() => goToPage(currentPage - 1)} 
              disabled={currentPage === 1}
            >
              ← 上一页
            </button>
            <div className="page-numbers">
              {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                let pageNum
                if (totalPages <= 5) {
                  pageNum = i + 1
                } else if (currentPage <= 3) {
                  pageNum = i + 1
                } else if (currentPage >= totalPages - 2) {
                  pageNum = totalPages - 4 + i
                } else {
                  pageNum = currentPage - 2 + i
                }
                return (
                  <button
                    key={pageNum}
                    className={`page-number ${currentPage === pageNum ? 'active' : ''}`}
                    onClick={() => goToPage(pageNum)}
                  >
                    {pageNum}
                  </button>
                )
              })}
            </div>
            <button 
              className="page-btn" 
              onClick={() => goToPage(currentPage + 1)} 
              disabled={currentPage === totalPages}
            >
              下一页 →
            </button>
          </div>
        )}
      </aside>

      <main className="chat-pane">
        <header className="hero-card">
          <div>
            <span className="eyebrow">统一问答入口</span>
            <h1>统一问答访问窗口</h1>
          </div>
          <button className="ghost-button" onClick={() => clearSession()}>
            退出
          </button>
        </header>

        <form className="composer-card" onSubmit={handleSend}>
          <textarea
            value={requestText}
            onChange={(event) => setRequestText(event.target.value)}
            placeholder="请输入你的需求"
          />
          <div className="composer-controls">
            <input value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} placeholder="工作区 ID" />
            <input value={sessionId} onChange={(event) => setSessionId(event.target.value)} placeholder="会话 ID" />
            <label>
              <input type="checkbox" checked={writeBack} onChange={(event) => setWriteBack(event.target.checked)} />
              写回记忆
            </label>
            <label>
              <input type="checkbox" checked={dryRun} onChange={(event) => setDryRun(event.target.checked)} />
              仅演练，不落库
            </label>
            <button type="submit" disabled={loading}>
              {loading ? (streamingActive ? '流式生成中...' : '发送中...') : '发送请求'}
            </button>
          </div>
        </form>

        {error ? <div className="error-banner">{error}</div> : null}

        <section className="response-layout">
          <section className="answer-card">
            <div className="section-header">
              <h3>自然语言回复</h3>
              <span className="status-chip">
                {streamingActive ? `流式中：${labelStage(streamPhase)}` : selectedResponse?.request_id || '等待请求'}
              </span>
            </div>
            <p className="answer-content">
              {selectedResponse?.answer || latestAssistantContent || '回复会显示在这里。'}
            </p>
          </section>

          <section className="trace-card">
            <div className="section-header">
              <h3>系统执行说明</h3>
              <span className="status-chip">{labelRequestType(selectedResponse?.execution_details.request_type || 'idle')}</span>
            </div>
            {selectedResponse ? (
              <div className="trace-grid">
                <article className="mini-card">
                  <h4>规划理由</h4>
                  <p>{selectedResponse.execution_details.plan_reasoning}</p>
                </article>
                <article className="mini-card">
                  <h4>阶段耗时</h4>
                  <ul className="stat-list">
                    {Object.entries(selectedResponse.trace.timing_ms).map(([key, value]) => (
                      <li key={key}>
                        <span>{labelStage(key)}</span>
                        <strong>{value} ms</strong>
                      </li>
                    ))}
                  </ul>
                </article>
                <article className="mini-card">
                  <h4>读取来源</h4>
                  <ul className="stat-list">
                    {Object.entries(selectedResponse.execution_details.read_layers).map(([key, value]) => (
                      <li key={key}>
                        <span>{labelMemoryType(key)}</span>
                        <strong>{value}</strong>
                      </li>
                    ))}
                  </ul>
                </article>
                <article className="mini-card">
                  <h4>写入去向</h4>
                  <ul className="stat-list">
                    {Object.entries(selectedResponse.execution_details.write_targets).map(([key, value]) => (
                      <li key={key}>
                        <span>{labelMemoryType(key)}</span>
                        <strong>{value}</strong>
                      </li>
                    ))}
                  </ul>
                </article>
                <article className="mini-card wide">
                  <h4>命中的记忆块</h4>
                  <div className="chip-list">
                    {selectedResponse.memory_blocks.map((block, idx) => (
                      <span key={`mem-${idx}`} className="chip">
                        {labelMemoryType(block.memory_type)}：{block.title}
                      </span>
                    ))}
                  </div>
                </article>
                <article className="mini-card wide">
                  <h4>写入与降级</h4>
                  <div className="chip-list">
                    {selectedResponse.writes.map((item, idx) => (
                      <span key={`write-${idx}`} className="chip accent">
                        {labelMemoryType(item.target)}：{item.summary}
                      </span>
                    ))}
                    {selectedResponse.trace.degradation_reasons.map((item, idx) => (
                      <span key={`deg-${idx}`} className="chip warning">
                        {item}
                      </span>
                    ))}
                  </div>
                </article>
              </div>
            ) : (
              <p className="muted">发送请求后，这里会展示后端在回答过程中做了什么。</p>
            )}
          </section>
        </section>
      </main>
    </div>
  )
}

export default App
