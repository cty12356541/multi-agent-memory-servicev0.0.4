# NLP 内核驱动的前后端重构规范

## Why

当前系统从 LLM 驱动的内核重构为基于 NLP（HanLP）的自编排内核，原有的前后端 API 设计不再适配新的内核架构。NLP 内核提供了结构化记忆处理、多维度查询、多filter检索等能力，需要重新设计前后端接口以充分发挥这些能力。

## What Changes

### 核心变化

1. **移除 LLM 依赖的 API 设计**
   - NLP 内核完全基于 HanLP，不调用任何 LLM API
   - 所有处理流程：分词 → 实体识别 → 关系抽取 → 关键词提取 → 时间识别
   - 后处理流程：清洗 → 去重 → 重排 → 摘要 → 格式化

2. **新增 NLP 处理相关 API**
   - `POST /api/v1/nlp/process` - 文本结构化处理
   - `POST /api/v1/nlp/query` - 查询处理（重写+扩展）
   - `POST /api/v1/nlp/chunk` - 语义分块
   - `POST /api/v1/nlp/filter` - 多维度过滤

3. **MemCube 数据模型**
   - 结构化记忆数据模型，包含完整 NLP 标注
   - 支持类型：parameter/event/preference/knowledge
   - 敏感度等级：PII_L1/L2/L3

4. **流式 SSE 事件类型扩展**
   - 新增 NLP 处理阶段事件
   - 支持中间结果展示

### BREAKING

- 移除原有的 `/api/v1/chat/query` 端点（基于 LLM）
- 移除原有的 `/api/v1/memory/stream` 端点（实现不完整）
- 重构 `/api/v1/memory` 相关端点以适配 MemCube 模型

## Impact

### Affected Specs
- 记忆服务 API 规范
- 前端用户界面规范
- 前端管理界面规范

### Affected Code
- `src/memory_service/api/routes.py` - 路由重构
- `src/memory_service/api/schemas.py` - 数据模型更新
- `frontend-user/src/api.ts` - API 调用重构
- `frontend-admin/src/api.ts` - API 调用重构

## ADDED Requirements

### Requirement: NLP 文本处理 API
系统 SHALL 提供文本结构化处理能力，将原始文本转换为带完整 NLP 标注的 MemCube

#### Scenario: 处理用户输入文本
- **WHEN** 前端发送 POST `/api/v1/nlp/process` 请求，包含原始文本
- **THEN** 返回包含实体列表、关系列表、关键词列表、时间信息的结构化结果

### Requirement: NLP 查询处理 API
系统 SHALL 提供查询处理能力，包括核心实体提取、时间范围识别、查询扩展、多维过滤器构建

#### Scenario: 处理用户查询
- **WHEN** 前端发送 POST `/api/v1/nlp/query` 请求，包含用户查询字符串
- **THEN** 返回处理后的查询对象，包含 original、entities、actions、time_range、rewritten、filters

### Requirement: 语义分块 API
系统 SHALL 提供基于语义的文本分块能力，支持多级边界检测

#### Scenario: 分块长文本
- **WHEN** 前端发送 POST `/api/v1/nlp/chunk` 请求，包含长文本和分块参数
- **THEN** 返回语义分块列表，每个块包含 text、start、end、score

### Requirement: MemCube 记忆存储 API
系统 SHALL 提供基于 MemCube 模型的结构化记忆存储能力

#### Scenario: 存储结构化记忆
- **WHEN** 前端发送 POST `/api/v1/memory/memcube` 请求，包含 MemCube 数据
- **THEN** 系统存储记忆并返回 mem_id

### Requirement: MemCube 记忆检索 API
系统 SHALL 提供基于 MemCube 模型的结构化记忆检索能力

#### Scenario: 检索记忆
- **WHEN** 前端发送 POST `/api/v1/memory/recall` 请求，包含查询和过滤器
- **THEN** 返回匹配的 MemCube 列表，并经过后处理（去重、重排、格式化）

### Requirement: 流式 NLP 处理
系统 SHALL 提供流式 NLP 处理能力，实时展示处理阶段和中间结果

#### Scenario: 流式处理文本
- **WHEN** 前端发送 POST `/api/v1/nlp/stream` 请求
- **THEN** 服务器通过 SSE 返回 phase、entity、keyword、result 等事件

## MODIFIED Requirements

### Requirement: 健康检查端点
原有 `/health` 端点需扩展，新增 NLP 引擎状态检查

#### Scenario: 检查服务健康状态
- **WHEN** GET `/api/v1/health` 请求
- **THEN** 返回包含 NLP 引擎状态的健康信息

### Requirement: 认证端点
认证端点保持不变，继续支持 login、register、refresh、me

## Architecture Design

### 后端架构

```
┌─────────────────────────────────────────────────────────────────┐
│                         FastAPI Layer                            │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │  Auth    │  │  NLP     │  │  Memory  │  │ Dashboard│       │
│  │ Routes   │  │ Routes   │  │ Routes   │  │ Routes   │       │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘       │
│       │             │             │             │              │
│  ┌────┴─────────────┴─────────────┴─────────────┴────┐         │
│  │                    Schemas Layer                    │         │
│  │  NLPRequest/Response | MemCubeRequest/Response     │         │
│  └─────────────────────────┬───────────────────────────┘         │
└────────────────────────────┼────────────────────────────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────┐
│                    NLP Kernel (HanLP)                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │ HanLPEngine │  │QueryProcessor│ │MemCubeGen   │             │
│  │ - tokenize  │  │ - process   │  │ - generate  │             │
│  │ - extract   │  │ - rewrite   │  │ - chunk     │             │
│  │   entities  │  │ - filters   │  │             │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │SemChunker   │  │MultiFilter  │  │PostProcessor │             │
│  │ - chunk     │  │ - build     │  │ - clean     │             │
│  │             │  │   filters   │  │ - dedup     │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
└─────────────────────────────────────────────────────────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────┐
│                      Storage Layer                                │
│  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐    │
│  │ Redis  │  │ Postgres│  │ Qdrant │  │ Neo4j  │  │  NLP   │    │
│  │(Short) │  │ (Mid)  │  │(Vector)│  │(Graph) │  │ Cache  │    │
│  └────────┘  └────────┘  └────────┘  └────────┘  └────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

### API 端点设计

#### NLP Routes (`/api/v1/nlp`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/process` | 文本结构化处理 |
| POST | `/query` | 查询处理（重写+扩展） |
| POST | `/chunk` | 语义分块 |
| POST | `/filter` | 多维度过滤 |
| POST | `/stream` | 流式 NLP 处理 |

#### Memory Routes (`/api/v1/memory`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/memcube` | 存储 MemCube |
| POST | `/recall` | 检索 MemCube |
| GET | `/memcube/{id}` | 获取单个 MemCube |
| DELETE | `/memcube/{id}` | 删除 MemCube |
| POST | `/write` | 写入记忆（生成 MemCube） |
| POST | `/read` | 读取记忆（返回 MemCube） |

### 前端架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      React Frontend                              │
│                                                                  │
│  ┌─────────────────┐           ┌─────────────────┐            │
│  │  frontend-user  │           │ frontend-admin  │            │
│  │  ┌───────────┐  │           │  ┌───────────┐  │            │
│  │  │  Chat UI  │  │           │  │ Dashboard │  │            │
│  │  │  Memory   │  │           │  │   Users   │  │            │
│  │  │  NLP Feed │  │           │  │  Metrics  │  │            │
│  │  └───────────┘  │           │  └───────────┘  │            │
│  │       │         │           │       │         │            │
│  │  ┌────┴────┐    │           │  ┌────┴────┐    │            │
│  │  │api.ts   │    │           │  │api.ts   │    │            │
│  │  │NLP Hooks│    │           │  │Admin    │    │            │
│  │  │MemCube  │    │           │  │ Hooks   │    │            │
│  │  └─────────┘    │           │  └─────────┘    │            │
│  └─────────────────┘           └─────────────────┘            │
└─────────────────────────────────────────────────────────────────┘
```

### 前端 Hook 设计

```typescript
// useNLP - NLP 处理 hook
useNLP.process(text)      // 结构化处理
useNLP.query(query)        // 查询处理
useNLP.chunk(text)        // 语义分块

// useMemCube - 记忆管理 hook
useMemCube.store(memcube)  // 存储记忆
useMemCube.recall(query, filters)  // 检索记忆
useMemCube.get(id)        // 获取单个

// useStream - 流式处理 hook
useStream.nlp(text)       // 流式 NLP
```
