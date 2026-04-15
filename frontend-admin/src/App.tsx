import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import './App.css'
import {
  api,
  isAccessTokenExpiredError,
  type ApiKeyResponse,
  type DashboardOverview,
  type MemoryActivity,
  type RequestItem,
  type StreamDebugEvent,
  type UsersResponse,
} from './api'

const requestTypeLabels: Record<string, string> = {
  query: '查询',
  write: '写入',
  summarize: '总结',
  promote: '晋升',
  mixed: '混合',
  unknown: '未知',
}

const stageLabels: Record<string, string> = {
  interpret: '意图解析',
  recall: '记忆召回',
  rerank: '结果重排',
  write: '写入执行',
  promote: '知识晋升',
  format: '结果格式化',
}

const memoryTypeLabels: Record<string, string> = {
  short_term: '短期记忆',
  mid_term_log: '中期日志',
  long_term_vector: '向量知识',
  long_term_relational: '规范事实',
  long_term_graph: '关系图谱',
  promotion: '知识晋升',
}

const roleLabels: Record<string, string> = {
  admin: '管理员',
  user: '普通用户',
  viewer: '只读用户',
  operator: '运维用户',
  legacy: '旧令牌用户',
}

const permissionLabels: Record<string, string> = {
  read: '只读',
  write: '只写',
  read_write: '读写',
}

const statusLabels: Record<string, string> = {
  ok: '成功',
  error: '失败',
  idle: '空闲',
  up: '正常',
  down: '异常',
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

function labelRole(value: string) {
  return roleLabels[value] || value
}

function labelPermission(value: string) {
  return permissionLabels[value] || value
}

function labelStatus(value: string) {
  return statusLabels[value] || value
}

function toFriendlyAuthError(message: string): string {
  if (isAccessTokenExpiredError(message)) {
    return '登录状态已过期，请重新输入账号密码登录。'
  }
  if (message === 'Invalid username or password') {
    return '用户名或密码错误，请重试。'
  }
  if (message === 'Bearer token missing') {
    return '未检测到登录状态，请先登录。'
  }
  return message || '登录失败，请稍后重试'
}

function App() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [activeView, setActiveView] = useState<'overview' | 'requests' | 'memory' | 'users'>('overview')
  const [loginForm, setLoginForm] = useState({ username: 'admin', password: 'admin123456' })
  const [createForm, setCreateForm] = useState({ username: '', email: '', password: '' })
  const [token, setToken] = useState(() => localStorage.getItem('memory-admin-token') ?? '')
  const tokenRef = useRef(token)
  const [currentUser, setCurrentUser] = useState<{ username: string; roles: string[] } | null>(null)
  const [overview, setOverview] = useState<DashboardOverview | null>(null)
  const [requests, setRequests] = useState<RequestItem[]>([])
  const [selectedRequest, setSelectedRequest] = useState<RequestItem | null>(null)
  const [activity, setActivity] = useState<MemoryActivity | null>(null)
  const [users, setUsers] = useState<UsersResponse | null>(null)
  const [issuedKey, setIssuedKey] = useState<ApiKeyResponse | null>(null)
  const [statusMessage, setStatusMessage] = useState<string>('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [streamProbeText, setStreamProbeText] = useState('请用三点概述当前系统状态')
  const [streamProbeRunning, setStreamProbeRunning] = useState(false)
  const [streamProbeEvents, setStreamProbeEvents] = useState<
    Array<{ ts: string; summary: string }>
  >([])
  
  // 请求追踪分页相关状态
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  
  // 记忆流向分页相关状态
  const [memoryPage, setMemoryPage] = useState(1)
  const [memoryPageSize, setMemoryPageSize] = useState(10)
  
  // 用户权限分页相关状态
  const [usersPage, setUsersPage] = useState(1)
  const [usersPageSize, setUsersPageSize] = useState(10)

  useEffect(() => {
    tokenRef.current = token
  }, [token])

  function applySessionTokens(access: string) {
    tokenRef.current = access
    localStorage.setItem('memory-admin-token', access)
    setToken(access)
  }

  function clearSession() {
    tokenRef.current = ''
    setToken('')
    setCurrentUser(null)
    localStorage.removeItem('memory-admin-token')
  }

  async function withAccessToken<T>(fn: (access: string) => Promise<T>): Promise<T> {
    try {
      return await fn(tokenRef.current)
    } catch (e) {
      const msg = e instanceof Error ? e.message : ''
      if (isAccessTokenExpiredError(msg)) {
        clearSession()
        throw new Error('登录状态已过期，请重新输入账号密码登录。')
      }
      throw e
    }
  }

  useEffect(() => {
    if (!token) {
      setCurrentUser(null)
      return
    }
    localStorage.setItem('memory-admin-token', token)
    let cancelled = false
    void (async () => {
      try {
        const user = await api.me(token)
        if (!cancelled) {
          setCurrentUser({ username: user.username, roles: user.roles })
          setError('')
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : ''
        if (!cancelled) {
          setError(toFriendlyAuthError(msg))
          clearSession()
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [token])

  useEffect(() => {
    if (!token) {
      return
    }
    void loadView(activeView)
  }, [token, activeView, memoryPage, memoryPageSize, usersPage, usersPageSize])
  
  // 当切换视图时重置分页
  useEffect(() => {
    setCurrentPage(1)
    setMemoryPage(1)
    setUsersPage(1)
  }, [activeView])

  async function loadView(view: typeof activeView) {
    setLoading(true)
    setError('')
    try {
      await withAccessToken(async (access) => {
        if (view === 'overview') {
          const data = await api.overview(access)
          setOverview(data)
        }
        if (view === 'requests') {
          const data = await api.requests(access)
          setRequests(data.items)
          if (data.items[0]) {
            const detail = await api.requestDetail(access, data.items[0].request_id)
            setSelectedRequest(detail)
          } else {
            setSelectedRequest(null)
          }
        }
        if (view === 'memory') {
          setActivity(
            await api.memoryActivity(access, (memoryPage - 1) * memoryPageSize, memoryPageSize),
          )
        }
        if (view === 'users') {
          setUsers(await api.users(access, (usersPage - 1) * usersPageSize, usersPageSize))
        }
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      const response = await api.login(loginForm.username, loginForm.password)
      applySessionTokens(response.tokens.access_token)
      setCurrentUser({ username: response.user.username, roles: response.user.roles })
      setStatusMessage('管理端已登录')
    } catch (err) {
      const msg = err instanceof Error ? err.message : ''
      setError(toFriendlyAuthError(msg))
    } finally {
      setLoading(false)
    }
  }

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      await api.register(createForm.username, createForm.email, createForm.password)
      setCreateForm({ username: '', email: '', password: '' })
      setStatusMessage('用户已注册，可在下方继续分配角色')
      setUsers(
        await withAccessToken((access) =>
          api.users(access, (usersPage - 1) * usersPageSize, usersPageSize),
        ),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建用户失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  async function handlePromoteRole(userId: string, roles: string[]) {
    try {
      const nextRoles = roles.includes('admin') ? ['user'] : ['admin']
      await withAccessToken((access) => api.updateUserRoles(access, userId, nextRoles))
      setUsers(
        await withAccessToken((access) =>
          api.users(access, (usersPage - 1) * usersPageSize, usersPageSize),
        ),
      )
      setStatusMessage(`角色已更新为 ${nextRoles.map(labelRole).join('、')}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '角色更新失败，请稍后重试')
    }
  }

  async function handleToggleStatus(userId: string, isActive: boolean) {
    try {
      await withAccessToken((access) => api.updateUserStatus(access, userId, !isActive))
      setUsers(
        await withAccessToken((access) =>
          api.users(access, (usersPage - 1) * usersPageSize, usersPageSize),
        ),
      )
      setStatusMessage(!isActive ? '用户已启用' : '用户已停用')
    } catch (err) {
      setError(err instanceof Error ? err.message : '状态更新失败，请稍后重试')
    }
  }

  async function handleIssueKey(userId: string, username: string) {
    try {
      const key = await withAccessToken((access) =>
        api.createApiKey(access, userId, `${username}-web-key`),
      )
      setIssuedKey(key)
      setStatusMessage(`已为 ${username} 签发新的 API 密钥`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '签发密钥失败，请稍后重试')
    }
  }

  async function handleRequestSelect(requestId: string) {
    try {
      setSelectedRequest(await withAccessToken((access) => api.requestDetail(access, requestId)))
    } catch (err) {
      setError(err instanceof Error ? err.message : '请求详情加载失败，请稍后重试')
    }
  }

  async function handleRunStreamProbe() {
    setStreamProbeRunning(true)
    setStreamProbeEvents([])
    setError('')
    try {
      await withAccessToken((access) =>
        api.debugStream(
          access,
          {
            agent_name: currentUser?.username || 'admin-debugger',
            request: streamProbeText,
            workspace_id: 'admin-stream-debug',
            session_id: `stream-${Date.now()}`,
            write_back: false,
            dry_run: false,
          },
          (ev: StreamDebugEvent) => {
            const at = new Date().toLocaleTimeString()
            let summary: string = ev.event
            if (ev.event === 'phase') {
              summary = `phase: ${ev.name}`
            } else if (ev.event === 'answer') {
              summary = `answer: ${(ev.text || '').slice(0, 80)}`
            } else if (ev.event === 'log') {
              summary = `log: ${ev.message || ''}`
            } else if (ev.event === 'llm_chunk') {
              summary = `llm_chunk: ${(ev.text || '').slice(0, 80)}`
            } else if (ev.event === 'error') {
              summary = `error: ${ev.detail || ev.error_type || 'unknown'}`
            } else if (ev.event === 'final') {
              summary = `final: answer_len=${(ev.response?.answer || '').length}`
            }
            setStreamProbeEvents((current) => [...current, { ts: at, summary }])
          },
        ),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : '流式探针执行失败')
    } finally {
      setStreamProbeRunning(false)
    }
  }

  function downloadBlob(filename: string, content: string, type: string) {
    const blob = new Blob([content], { type })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  }

  function handleExportStreamProbeJson() {
    if (streamProbeEvents.length === 0) return
    const content = JSON.stringify(streamProbeEvents, null, 2)
    downloadBlob(
      `stream-probe-${new Date().toISOString().replace(/[:.]/g, '-')}.json`,
      content,
      'application/json;charset=utf-8',
    )
  }

  function handleExportStreamProbeTxt() {
    if (streamProbeEvents.length === 0) return
    const content = streamProbeEvents.map((item) => `${item.ts} ${item.summary}`).join('\n')
    downloadBlob(
      `stream-probe-${new Date().toISOString().replace(/[:.]/g, '-')}.txt`,
      content,
      'text/plain;charset=utf-8',
    )
  }

  const navigation = useMemo(
    () => [
      { id: 'overview', label: '总览', subtitle: '系统状态与指标' },
      { id: 'requests', label: '请求追踪', subtitle: '查看执行明细' },
      { id: 'memory', label: '记忆流向', subtitle: '读写区域统计' },
      { id: 'users', label: '用户权限', subtitle: '注册、角色、密钥' },
    ] as const,
    [],
  )

  if (!token || !currentUser) {
    return (
      <main className="login-shell">
        <section className="login-card">
          <div>
            <span className="eyebrow">多智能体记忆服务</span>
            <h1>运营仪表盘</h1>
            <p className="muted">
              连接内核适配层，查看请求轨迹、记忆读写、依赖状态和用户权限。
            </p>
          </div>
          <form className="login-form" onSubmit={handleLogin}>
            <label>
              用户名
              <input
                value={loginForm.username}
                onChange={(event) => setLoginForm((current) => ({ ...current, username: event.target.value }))}
              />
            </label>
            <label>
              密码
              <input
                type="password"
                value={loginForm.password}
                onChange={(event) => setLoginForm((current) => ({ ...current, password: event.target.value }))}
              />
            </label>
            <button type="submit" disabled={loading}>
              {loading ? '登录中...' : '进入仪表盘'}
            </button>
          </form>
          <p className="hint">默认本地管理员：`admin / admin123456`</p>
          {error ? <p className="error-banner">{error}</p> : null}
        </section>
      </main>
    )
  }

  return (
    <div className="dashboard-shell">
      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div>
            <span className="eyebrow">控制台</span>
            <h2>管理后台</h2>
          </div>
          <button className="ghost-button" onClick={() => setMenuOpen(false)}>
            关闭
          </button>
        </div>
        <nav className="nav-list">
          {navigation.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${activeView === item.id ? 'active' : ''}`}
              onClick={() => {
                setActiveView(item.id)
                setMenuOpen(false)
              }}
            >
              <strong>{item.label}</strong>
              <span>{item.subtitle}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <p>{currentUser.username}</p>
          <span>{currentUser.roles.map((role) => labelRole(role)).join('、')}</span>
          <button className="ghost-button" onClick={() => clearSession()}>
            退出
          </button>
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="topbar">
          <button className="menu-button" onClick={() => setMenuOpen((current) => !current)}>
            ☰
          </button>
          <div>
            <span className="eyebrow">适配层与内核观测</span>
            <h1>多智能体记忆服务运营中心</h1>
          </div>
          <div className="status-chip">接口：{api.baseUrl}</div>
        </header>

        {error ? <div className="error-banner">{error}</div> : null}
        {statusMessage ? <div className="info-banner">{statusMessage}</div> : null}

        {activeView === 'overview' && overview ? (
          <section className="page-grid">
            <div className="hero-panel">
              <h3>系统运行总览</h3>
              <div className="metrics-row">
                <article className="metric-card">
                  <span>请求总量</span>
                  <strong>{overview.overview.total_requests}</strong>
                </article>
                <article className="metric-card">
                  <span>成功率</span>
                  <strong>{Math.round(overview.overview.success_rate * 100)}%</strong>
                </article>
                <article className="metric-card">
                  <span>平均耗时</span>
                  <strong>{overview.overview.average_duration_ms} ms</strong>
                </article>
                <article className="metric-card">
                  <span>错误数</span>
                  <strong>{overview.overview.failed_requests}</strong>
                </article>
              </div>
            </div>
            <section className="card">
              <h3>依赖健康</h3>
              <div className="pill-grid">
                {Object.entries(overview.health).map(([name, item]) => (
                  <div key={name} className={`health-pill ${item.status}`}>
                    <strong>{name === 'redis' ? 'Redis' : name === 'postgres' ? 'PostgreSQL' : name === 'qdrant' ? 'Qdrant' : name === 'neo4j' ? 'Neo4j' : name}</strong>
                    <span>{labelStatus(item.status)}</span>
                    <small>{item.detail}</small>
                  </div>
                ))}
              </div>
            </section>
            <section className="card">
              <h3>读取热点层</h3>
              <ul className="stat-list">
                {Object.entries(overview.overview.read_layers).map(([layer, count]) => (
                  <li key={layer}>
                    <span>{labelMemoryType(layer)}</span>
                    <strong>{count}</strong>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h3>写入目标层</h3>
              <ul className="stat-list">
                {Object.entries(overview.overview.write_targets).map(([layer, count]) => (
                  <li key={layer}>
                    <span>{labelMemoryType(layer)}</span>
                    <strong>{count}</strong>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card wide">
              <h3>最近错误</h3>
              <div className="table-like">
                {overview.overview.recent_errors.length === 0 ? (
                  <p className="muted">最近请求没有记录到失败。</p>
                ) : (
                  overview.overview.recent_errors.map((item) => (
                    <div key={item.request_id} className="row">
                      <span>{item.request_id}</span>
                      <strong>{item.error_type ? labelStatus(item.error_type) : '未知错误'}</strong>
                      <p>{item.error_message || '没有详细错误信息'}</p>
                    </div>
                  ))
                )}
              </div>
            </section>
          </section>
        ) : null}

        {activeView === 'requests' ? (
          <section className="split-layout">
            <section className="card list-panel">
              <div className="card-header">
                <h3>最近请求</h3>
                <div className="list-controls">
                  <label className="page-size-selector">
                    每页:
                    <select value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}>
                      <option value={5}>5</option>
                      <option value={10}>10</option>
                      <option value={20}>20</option>
                      <option value={50}>50</option>
                    </select>
                  </label>
                  <span className="list-count">共 {requests.length} 条</span>
                  <button className="ghost-button" onClick={() => void loadView('requests')}>
                    刷新
                  </button>
                </div>
              </div>
              
              {/* 请求列表滑动条 */}
              <div className="list-slider-container">
                <input
                  type="range"
                  min="1"
                  max={Math.ceil(requests.length / pageSize) || 1}
                  value={currentPage}
                  onChange={(e) => setCurrentPage(Number(e.target.value))}
                  className="list-slider"
                  disabled={requests.length <= pageSize}
                />
                <span className="slider-label">第 {currentPage}/{Math.ceil(requests.length / pageSize) || 1} 页</span>
              </div>
              
              <div className="request-list">
                {requests.slice((currentPage - 1) * pageSize, currentPage * pageSize).map((item) => (
                  <button
                    key={item.request_id}
                    className={`request-item ${selectedRequest?.request_id === item.request_id ? 'selected' : ''}`}
                    onClick={() => void handleRequestSelect(item.request_id)}
                  >
                    <strong>{item.request_id}</strong>
                    <span>{labelRequestType(item.execution_details?.request_type)}</span>
                    <small>{item.duration_ms} ms</small>
                  </button>
                ))}
              </div>
              
              {/* 分页控制 */}
              {requests.length > pageSize && (
                <div className="pagination-controls">
                  <button 
                    className="page-btn" 
                    onClick={() => setCurrentPage(p => Math.max(1, p - 1))} 
                    disabled={currentPage === 1}
                  >
                    ← 上一页
                  </button>
                  <div className="page-numbers">
                    {Array.from({ length: Math.min(5, Math.ceil(requests.length / pageSize)) }, (_, i) => {
                      const totalPages = Math.ceil(requests.length / pageSize)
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
                          onClick={() => setCurrentPage(pageNum)}
                        >
                          {pageNum}
                        </button>
                      )
                    })}
                  </div>
                  <button 
                    className="page-btn" 
                    onClick={() => setCurrentPage(p => Math.min(Math.ceil(requests.length / pageSize), p + 1))} 
                    disabled={currentPage >= Math.ceil(requests.length / pageSize)}
                  >
                    下一页 →
                  </button>
                </div>
              )}
            </section>
            <section className="card detail-panel">
              <div className="card-header">
                <h3>执行详情</h3>
                <span className={`status-dot ${selectedRequest?.status || 'idle'}`}>
                  {labelStatus(selectedRequest?.status || 'idle')}
                </span>
              </div>
              {selectedRequest ? (
                <>
                  <p className="detail-question">{selectedRequest.execution_details?.request_text}</p>
                  <div className="detail-grid">
                    <article>
                      <h4>规划</h4>
                      <p>{selectedRequest.execution_details?.plan_reasoning || '当前没有记录到规划说明。'}</p>
                    </article>
                    <article>
                      <h4>阶段耗时</h4>
                      <ul className="stat-list compact">
                        {Object.entries(selectedRequest.trace?.timing_ms || {}).map(([key, value]) => (
                          <li key={key}>
                            <span>{labelStage(key)}</span>
                            <strong>{value} ms</strong>
                          </li>
                        ))}
                      </ul>
                    </article>
                    <article>
                      <h4>读取层</h4>
                      <ul className="stat-list compact">
                        {Object.entries(selectedRequest.execution_details?.read_layers || {}).map(([key, value]) => (
                          <li key={key}>
                            <span>{labelMemoryType(key)}</span>
                            <strong>{value}</strong>
                          </li>
                        ))}
                      </ul>
                    </article>
                    <article>
                      <h4>写入层</h4>
                      <ul className="stat-list compact">
                        {Object.entries(selectedRequest.execution_details?.write_targets || {}).map(([key, value]) => (
                          <li key={key}>
                            <span>{labelMemoryType(key)}</span>
                            <strong>{value}</strong>
                          </li>
                        ))}
                      </ul>
                    </article>
                  </div>
                  <section className="card inset-card">
                    <h4>命中的记忆与写入</h4>
                    <div className="chip-list">
                      {(selectedRequest.execution_details?.memory_titles || []).map((title, idx) => (
                        <span key={`mem-${idx}`} className="chip">{title}</span>
                      ))}
                      {(selectedRequest.execution_details?.write_summaries || []).map((summary, idx) => (
                        <span key={`write-${idx}`} className="chip accent">{summary}</span>
                      ))}
                    </div>
                  </section>
                  {selectedRequest.answer_preview ? (
                    <section className="card inset-card">
                      <h4>系统回复</h4>
                      <div className="wide-code">{selectedRequest.answer_preview}</div>
                    </section>
                  ) : null}
                  <section className="card inset-card">
                    <h4>原始 Trace 关键字段</h4>
                    <div className="chip-list">
                      <span className="chip">请求状态：{labelStatus(selectedRequest.status)}</span>
                      <span className="chip">请求类型：{labelRequestType(selectedRequest.execution_details?.request_type)}</span>
                      {selectedRequest.error_type ? (
                        <span className="chip warning">错误类型：{selectedRequest.error_type}</span>
                      ) : null}
                      {(selectedRequest.trace?.degradation_info || []).map((item, idx) => (
                        <span key={`deg-${idx}`} className="chip warning">降级枚举：{item}</span>
                      ))}
                    </div>
                  </section>
                </>
              ) : (
                <p className="muted">选择左侧请求查看完整追踪。</p>
              )}
              <section className="card inset-card">
                <h4>实时流式监控（SSE 探针）</h4>
                <div className="stream-probe-controls">
                  <input
                    value={streamProbeText}
                    onChange={(event) => setStreamProbeText(event.target.value)}
                    placeholder="输入探针请求文本"
                  />
                  <button
                    type="button"
                    className="ghost-button"
                    disabled={streamProbeRunning || !streamProbeText.trim()}
                    onClick={() => void handleRunStreamProbe()}
                  >
                    {streamProbeRunning ? '监听中...' : '运行流式探针'}
                  </button>
                  <button
                    type="button"
                    className="ghost-button"
                    disabled={streamProbeEvents.length === 0}
                    onClick={handleExportStreamProbeJson}
                  >
                    导出 JSON
                  </button>
                  <button
                    type="button"
                    className="ghost-button"
                    disabled={streamProbeEvents.length === 0}
                    onClick={handleExportStreamProbeTxt}
                  >
                    导出 TXT
                  </button>
                </div>
                <div className="stream-probe-log">
                  {streamProbeEvents.length === 0 ? (
                    <p className="muted">点击“运行流式探针”后，这里会实时显示 phase / answer / final 事件。</p>
                  ) : (
                    streamProbeEvents.map((item, idx) => (
                      <div key={`${item.ts}-${idx}`} className="stream-probe-row">
                        <span>{item.ts}</span>
                        <code>{item.summary}</code>
                      </div>
                    ))
                  )}
                </div>
              </section>
            </section>
          </section>
        ) : null}

        {activeView === 'memory' && activity ? (
          <section className="card">
            <div className="card-header">
              <h3>记忆层活动流</h3>
              <div className="list-controls">
                <label className="page-size-selector">
                  每页:
                  <select value={memoryPageSize} onChange={(e) => { setMemoryPageSize(Number(e.target.value)); setMemoryPage(1); }}>
                    <option value={5}>5</option>
                    <option value={10}>10</option>
                    <option value={20}>20</option>
                    <option value={50}>50</option>
                  </select>
                </label>
                <span className="list-count">共 {activity.total} 条</span>
                <button className="ghost-button" onClick={() => void loadView('memory')}>
                  刷新
                </button>
              </div>
            </div>
            <div className="activity-grid">
              {activity.items.map((item) => (
                <article key={item.request_id} className="activity-card">
                  <strong>{item.request_id}</strong>
                  <div className="info-row">
                    <span>读：{Object.entries(item.read_layers).map(([key, value]) => `${labelMemoryType(key)}(${value})`).join('、') || '无'}</span>
                    <span>写：{Object.entries(item.write_targets).map(([key, value]) => `${labelMemoryType(key)}(${value})`).join('、') || '无'}</span>
                  </div>
                  <small>降级：{item.degradations.join('、') || '无'}</small>
                </article>
              ))}
            </div>
            
            {/* 记忆流向分页控制 */}
            {activity.total > memoryPageSize && (
              <div className="pagination-controls">
                <button 
                  className="page-btn" 
                  onClick={() => setMemoryPage(p => Math.max(1, p - 1))} 
                  disabled={memoryPage === 1}
                >
                  ← 上一页
                </button>
                <div className="page-numbers">
                  {Array.from({ length: Math.min(5, Math.ceil(activity.total / memoryPageSize)) }, (_, i) => {
                    const totalPages = Math.ceil(activity.total / memoryPageSize)
                    let pageNum
                    if (totalPages <= 5) {
                      pageNum = i + 1
                    } else if (memoryPage <= 3) {
                      pageNum = i + 1
                    } else if (memoryPage >= totalPages - 2) {
                      pageNum = totalPages - 4 + i
                    } else {
                      pageNum = memoryPage - 2 + i
                    }
                    return (
                      <button
                        key={pageNum}
                        className={`page-number ${memoryPage === pageNum ? 'active' : ''}`}
                        onClick={() => setMemoryPage(pageNum)}
                      >
                        {pageNum}
                      </button>
                    )
                  })}
                </div>
                <button 
                  className="page-btn" 
                  onClick={() => setMemoryPage(p => Math.min(Math.ceil(activity.total / memoryPageSize), p + 1))} 
                  disabled={memoryPage >= Math.ceil(activity.total / memoryPageSize)}
                >
                  下一页 →
                </button>
              </div>
            )}
          </section>
        ) : null}

        {activeView === 'users' ? (
          <section className="users-layout">
            <section className="card">
              <h3>注册用户</h3>
              <form className="inline-form" onSubmit={handleCreateUser}>
                <input
                  placeholder="用户名"
                  value={createForm.username}
                  onChange={(event) => setCreateForm((current) => ({ ...current, username: event.target.value }))}
                />
                <input
                  placeholder="邮箱"
                  value={createForm.email}
                  onChange={(event) => setCreateForm((current) => ({ ...current, email: event.target.value }))}
                />
                <input
                  type="password"
                  placeholder="密码"
                  value={createForm.password}
                  onChange={(event) => setCreateForm((current) => ({ ...current, password: event.target.value }))}
                />
                <button type="submit">创建</button>
              </form>
            </section>
            <section className="card">
              <div className="card-header">
                <h3>用户与角色</h3>
                <div className="list-controls">
                  <label className="page-size-selector">
                    每页:
                    <select value={usersPageSize} onChange={(e) => { setUsersPageSize(Number(e.target.value)); setUsersPage(1); }}>
                      <option value={5}>5</option>
                      <option value={10}>10</option>
                      <option value={20}>20</option>
                      <option value={50}>50</option>
                    </select>
                  </label>
                  <span className="list-count">共 {users?.total ?? 0} 条</span>
                  <button className="ghost-button" onClick={() => void loadView('users')}>
                    刷新
                  </button>
                </div>
              </div>
              <div className="user-grid">
                {users?.items?.map((user) => (
                  <article key={user.user_id} className="user-card">
                    <div>
                      <strong>{user.username}</strong>
                      <span>{user.email || '未填写邮箱'}</span>
                    </div>
                    <div className="chip-list">
                      {user.roles.map((role) => (
                        <span key={role} className="chip">{labelRole(role)}</span>
                      ))}
                      <span className="chip accent">{labelPermission(user.token_permission)}</span>
                    </div>
                    <div className="card-actions">
                      <button className="ghost-button" onClick={() => void handlePromoteRole(user.user_id, user.roles)}>
                        {user.roles.includes('admin') ? '降为用户' : '提升为管理员'}
                      </button>
                      <button className="ghost-button" onClick={() => void handleToggleStatus(user.user_id, user.is_active)}>
                        {user.is_active ? '停用' : '启用'}
                      </button>
                      <button onClick={() => void handleIssueKey(user.user_id, user.username)}>签发 API 密钥</button>
                    </div>
                  </article>
                ))}
              </div>
              
              {/* 用户权限分页控制 */}
              {(users?.total ?? 0) > usersPageSize && (
                <div className="pagination-controls">
                  <button 
                    className="page-btn" 
                    onClick={() => setUsersPage(p => Math.max(1, p - 1))} 
                    disabled={usersPage === 1}
                  >
                    ← 上一页
                  </button>
                  <div className="page-numbers">
                    {Array.from({ length: Math.min(5, Math.ceil((users?.total ?? 0) / usersPageSize)) }, (_, i) => {
                      const totalPages = Math.ceil((users?.total ?? 0) / usersPageSize)
                      let pageNum
                      if (totalPages <= 5) {
                        pageNum = i + 1
                      } else if (usersPage <= 3) {
                        pageNum = i + 1
                      } else if (usersPage >= totalPages - 2) {
                        pageNum = totalPages - 4 + i
                      } else {
                        pageNum = usersPage - 2 + i
                      }
                      return (
                        <button
                          key={pageNum}
                          className={`page-number ${usersPage === pageNum ? 'active' : ''}`}
                          onClick={() => setUsersPage(pageNum)}
                        >
                          {pageNum}
                        </button>
                      )
                    })}
                  </div>
                  <button 
                    className="page-btn" 
                    onClick={() => setUsersPage(p => Math.min(Math.ceil((users?.total ?? 0) / usersPageSize), p + 1))} 
                    disabled={usersPage >= Math.ceil((users?.total ?? 0) / usersPageSize)}
                  >
                    下一页 →
                  </button>
                </div>
              )}
            </section>
            {issuedKey ? (
              <section className="card">
                <h3>最新签发密钥</h3>
                <code className="wide-code">{issuedKey.api_key}</code>
              </section>
            ) : null}
          </section>
        ) : null}

        {loading ? <div className="loading-bar">加载中...</div> : null}
      </main>
    </div>
  )
}

export default App
