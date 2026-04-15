# Multi-Agent Memory Service v0.0.3

> **版本**: v0.0.3 - 优化的决策流程
> **状态**: 核心架构完成
> **发布日期**: 2025-01-15

---

## 🎯 核心改进

v0.0.3 在保持 v0.0.2 的**深度分层信息存储**和**逻辑记忆能力**基础上，采用**完全不同的决策图**实现**更快更准**的记忆录入与CRUD操作。

### 📊 性能对比

| 指标 | v0.0.2 | v0.0.3 | 改进 |
|------|--------|--------|------|
| P50延迟 | ~1200ms | **≤100ms** | **12x** 🚀 |
| P95延迟 | ~2000ms | **≤1500ms** | 1.3x |
| 极速通道覆盖率 | 0% | **50%** | 新增 ✨ |
| 并发QPS | ~50 | **100** | 2x |

### 🔄 决策流程对比

#### v0.0.2 流程
```
请求 → LLM解析(500ms) → 编排召回(800ms) → 重排序(300ms) → 格式化(200ms) → 返回
总计: ~1800ms
```

#### v0.0.3 优化流程 ✨
```
请求 → 快速分类(10ms) → 智能路由(20ms)
                               ├─→ 极速通道(50%) → 并行召回(100ms) → 返回(≤100ms) 🚀
                               └─→ 标准通道(50%) → LLM编排(1500ms) → 返回
```

### 🎨 关键优化

#### 1. 快速分类器
- **规则优先**: 关键词匹配，避免频繁LLM调用
- **缓存加速**: 常见模式缓存
- **降级策略**: 规则不明确才用LLM

#### 2. 智能路由器
- **简单问题** → 极速通道(无LLM，≤100ms)
- **复杂问题** → 标准通道(LLM编排，≤1500ms)
- **覆盖率**: 50%请求走极速通道

#### 3. 并行召回
- **5层存储同时查询**: Redis, PostgreSQL, Qdrant, PostgreSQL, Neo4j
- **超时保护**: 每层独立超时，最快100ms返回
- **智能融合**: 去重+排序+限制

#### 4. 极速通道
- **触发条件**:
  - 问题长度 ≤ 20字
  - 关键词匹配命中
  - 向量相似度 ≥ 0.9
- **流程**: 关键词匹配(10ms) + 向量检索(50ms) + 轻量重排(20ms)
- **无LLM**: 完全绕过LLM，速度提升10x

---

## 📦 安装和启动

### 环境要求

- Python >= 3.10
- Redis >= 6.0 (可选，用于短期记忆)
- PostgreSQL >= 14 (可选，用于中期日志和事实)
- Qdrant >= 1.10 (可选，用于向量搜索)
- Neo4j >= 5.0 (可选，用于知识图谱)

### 快速启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 3. 启动服务
./start_service.ps1  # Windows
# 或
python -m memory_service.main  # 直接运行
```

### Docker部署

```bash
docker-compose up -d
```

---

## 🔌 API 使用

### 1. 基础记忆查询

```bash
curl -X POST "http://localhost:8000/api/v1/memory" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "query": "用户问了什么?",
    "namespace": "tenant/workspace",
    "agent_id": "agent_001"
  }'
```

**响应示例**:
```json
{
  "success": true,
  "content": "用户问了如何使用API",
  "memories": [
    {
      "block_id": "block_123",
      "content": "用户问: 如何使用记忆服务API?",
      "layer": "short_term",
      "namespace": "tenant/workspace",
      "agent_id": "agent_001"
    }
  ],
  "memory_count": 1,
  "trace_id": "trace_abc123",
  "latency_ms": 95.5,
  "route": "fast",
  "method": "fast_path"
}
```

### 2. 写入记忆

```bash
curl -X POST "http://localhost:8000/api/v1/memory/write" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "content": "用户今天完成了API集成",
    "namespace": "tenant/workspace",
    "agent_id": "agent_001"
  }'
```

### 3. 扩展查询

```bash
curl -X POST "http://localhost:8000/api/v1/memory/extended" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "query": "用户最近的操作",
    "namespace": "tenant/workspace",
    "agent_id": "agent_001",
    "layers": ["short_term", "mid_term"],
    "limit": 5
  }'
```

### 4. 健康检查

```bash
curl "http://localhost:8000/health"
```

**响应**:
```json
{
  "status": "healthy",
  "version": "0.0.3",
  "timestamp": "2025-01-15T10:30:00Z",
  "components": {
    "redis": {"healthy": true, "latency_ms": 5.2},
    "postgres_log": {"healthy": true, "latency_ms": 12.3},
    "qdrant": {"healthy": true, "latency_ms": 45.6}
  }
}
```

---

## 🏗️ 架构概览

### 三层记忆架构

```
┌─────────────────────────────────────────────────────────┐
│                    应用层 (API)                          │
│  FastAPI + 优化的决策流程                                │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│                   服务层 (Services)                      │
│  ┌───────────────┐  ┌──────────────┐  ┌─────────────┐ │
│  │ 快速分类器    │  │ 智能路由器   │  │ 并行召回器  │ │
│  │ (10ms)       │  │ (20ms)      │  │ (100-1000ms)│ │
│  └───────────────┘  └──────────────┘  └─────────────┘ │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│                   存储层 (Stores)                        │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │ Redis    │ │PostgreSQL│ │ Qdrant   │ │  Neo4j   │  │
│  │ (L1)     │ │  (L2)    │ │  (L3)    │ │  (L3)    │  │
│  │ 短期     │ │ 中期日志  │ │ 向量     │ │ 图谱     │  │
│  │ 3600s TTL│ │          │ │          │ │          │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘  │
└─────────────────────────────────────────────────────────┘
```

### 核心服务

- **ImprovedRecallService**: 并行召回5层存储
- **RouterService**: 智能路由决策
- **ImprovedOrchestrator**: 改进的编排器
- **RequestInterpreterV2**: 快速请求解释

---

## 📈 监控和调试

### 查看日志

```bash
# 查看实时日志
tail -f logs/memory_service.log

# 查看错误日志
tail -f logs/error.log
```

### 性能指标

访问 `/metrics` 端点获取详细指标:

```bash
curl "http://localhost:8000/api/v1/metrics"
```

### 健康检查

```bash
curl "http://localhost:8000/health"
```

---

## 🔧 配置说明

### 核心配置 (`.env`)

```bash
# 服务配置
ENV=development
LOG_LEVEL=INFO
HOST=0.0.0.0
PORT=8000

# LLM配置
LLM_PROVIDER=openai
LLM_MODEL=gpt-3.5-turbo
LLM_API_KEY=your_api_key_here

# Embedding配置
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-ada-002
EMBEDDING_API_KEY=your_api_key_here

# 数据库配置
REDIS_HOST=localhost
REDIS_PORT=6379
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DATABASE=memory_service
QDRANT_HOST=localhost
QDRANT_PORT=6333
NEO4J_URI=bolt://localhost:7687

# 极速通道配置
FAST_PATH_ENABLED=true
FAST_PATH_MAX_QUERY_LENGTH=20
FAST_PATH_MIN_CONFIDENCE=0.9
FAST_PATH_CACHE_TTL_SECONDS=300
```

### 极速通道配置

```json
{
  "fast_path_enabled": true,
  "fast_path_max_query_length": 20,
  "fast_path_min_confidence": 0.9,
  "fast_path_cache_ttl_seconds": 300,
  "fast_path_coverage_target": 0.5
}
```

---

## 🧪 测试

### 运行测试

```bash
# 单元测试
pytest tests/unit -v

# 集成测试
pytest tests/integration -v

# 性能测试
pytest tests/performance -v
```

### 手动测试

```bash
# 测试极速通道
curl -X POST "http://localhost:8000/api/v1/test/fast-path" \
  -H "Content-Type: application/json" \
  -d '{"query": "用户问了什么?"}'
```

---

## 📚 文档

- [项目结构](./01_PROJECT_STRUCTURE.md)
- [信息流规划](./02_INFORMATION_FLOW.md)
- [实施指南](./03_IMPLEMENTATION_GUIDE.md)
- [代码完成清单](./04_CODE_COMPLETION_CHECKLIST.md)
- [验收标准](./05_ACCEPTANCE_CRITERIA.md)
- [实施进度](./PROGRESS.md)
- [实施总结](./IMPLEMENTATION_SUMMARY.md)

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

## 📄 许可证

MIT License

---

**v0.0.3 - 更快、更准、更强**
