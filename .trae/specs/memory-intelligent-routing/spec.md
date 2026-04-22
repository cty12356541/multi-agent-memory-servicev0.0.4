# 记忆系统特性评估与补全 Spec

## Why

当前记忆系统已具备基础架构（5层存储、NLP管线、并行召回），但两个核心智能特性——**长文本分层分析+分片落盘** 和 **基于数据类型的自动存储路由**——均只部分实现，缺少将各组件串联的关键逻辑。

## 现状评估

### 特性1: 长文本分层分析与分片落盘 — 部分实现


| 子功能                                 | 状态         | 说明                            |
| ----------------------------------- | ---------- | ----------------------------- |
| 语义分块 (SemanticChunker)              | ✅ 已实现      | 多级边界检测，可配置参数                  |
| NLP分析管线 (StructuredMemoryGenerator) | ✅ 已实现      | 实体/关系/关键词/时间/情感               |
| MemCube结构化模型                        | ✅ 已实现      | 完整的数据模型和类型分类                  |
| 层次化摘要                               | ⚠️ 部分      | extractive_summary存在但未集成到存储流程 |
| chunk间关联                            | ❌ 缺失       | 无父子关系、无文档ID追溯                 |
| 分层存储路由                              | ❌ 缺失       | 所有chunk平铺写入同一张表               |
| **对话类型输入优化**                        | ❌ **完全缺失** | 无多轮对话结构识别和处理                  |


### 特性2: 基于数据类型的自动存储路由 — 部分实现


| 子功能                        | 状态         | 说明                                   |
| -------------------------- | ---------- | ------------------------------------ |
| 5层存储后端                     | ✅ 已实现      | Redis/PG-Mid/Qdrant/PG-Fact/Neo4j    |
| 查询时路由 (RouterService)      | ✅ 已实现      | 极速通道/标准通道                            |
| 后台提升 (PromotionWorker)     | ⚠️ 部分      | 仅vector+fact，无Neo4j                  |
| 记忆类型分类 (classify_mem_type) | ✅ 已实现      | parameter/event/preference/knowledge |
| **写入时数据类型自动路由**            | ❌ **关键缺失** | 所有数据只写PG mid_term                    |
| **结构化→SQL自动路由**            | ❌ 缺失       | classify结果未映射到存储后端                   |
| **语义→向量库自动路由**             | ❌ 缺失       | 无写入时embedding+Qdrant                 |
| **关系→Neo4j自动路由**           | ❌ 缺失       | NLP提取的关系未写入图谱                        |


## What Changes

### 变更1: 长文本分层分析与对话优化

- 新增 `ConversationAnalyzer` — 识别多轮对话结构，提取每轮的用户意图和助手响应
- 新增 `HierarchicalSummarizer` — 生成chunk级和文档级两层摘要
- 修改 `StructuredMemoryGenerator` — 增加chunk间关联（parent_doc_id, chunk_index）
- 修改写入流程 — 支持分层存储（摘要→短期, chunk→中期, 实体→长期）

### 变更2: 写入时自动智能路由

- 新增 `WriteRouter` — 根据数据特征自动决定存储目标
  - 结构化事实 (parameter/knowledge类型 + 高置信度) → PostgreSQL Fact Store
  - 语义内容 (event/preference类型 + 需要模糊搜索) → Qdrant Vector Store
  - 关系三元组 (NER提取的实体关系) → Neo4j Graph Store
- 修改 `routes.py` 写入API — 集成 WriteRouter，替代当前的"全部写mid_term"逻辑
- 修改 `PromotionWorker` — 补全Neo4j关系写入路径

## Impact

- Affected code: `routes.py`, `structured_memory_generator.py`, `promotion_worker.py`, `recall_service*.py`
- Affected APIs: `POST /api/v1/memory/write`, `POST /api/v1/nlp/process`
- 新增文件: `write_router.py`, `conversation_analyzer.py`, `hierarchical_summarizer.py`

## ADDED Requirements

### Requirement: 长文本分层分析与分片落盘

系统 SHALL 对长文本输入（>500字符）自动执行以下流程：

1. **语义分块**: 使用已有的 SemanticChunker 将文本分割为语义完整的chunk
2. **层次化分析**: 对每个chunk执行NLP分析，并生成chunk级摘要；对全部chunk聚合后生成文档级摘要
3. **chunk间关联**: 每个MemCube记录 parent_doc_id 和 chunk_index，支持追溯到原始输入
4. **分层存储**: 文档级摘要存入Redis短期记忆，各chunk存入PG中期日志，提取的事实/关系分别路由到对应长期存储

#### Scenario: 长文本输入处理

- **WHEN** 用户输入一段 >500字符 的长文本
- **THEN** 系统：
  1. 自动将其分割为多个语义chunk
  2. 每个chunk独立进行NER/关系/关键词/情感分析
  3. 生成文档级摘要和chunk级摘要
  4. 按分层策略存储到不同存储层
  5. 记录chunk间关联关系

### Requirement: 对话类型输入特殊优化

系统 SHALL 识别多轮对话格式的输入，并进行特殊处理：

1. **对话结构识别**: 检测"用户说...助手答..."的交替模式
2. **逐轮分析**: 对每轮对话独立提取意图、实体、情感
3. **上下文关联**: 记录轮次间的语义演进关系
4. **对话摘要**: 生成对话级别的摘要（区别于长文本摘要）

#### Scenario: 多轮对话输入处理

- **WHEN** 输入文本包含多轮对话结构（如 "用户: ... 助手: ..." 格式）
- **THEN** 系统自动识别对话轮次，按轮次分别分析和存储，并保留轮次间的上下文关系

### Requirement: 写入时自动智能路由

系统 SHALL 在数据写入时自动分析数据特征并路由到最合适的存储后端：

1. **数据类型检测**: 基于已有的 classify_mem_type 和 NLP 分析结果判断数据特征
2. **路由规则**:
  - 结构化事实（高置信度的主谓宾三元组）→ PostgreSQL Fact Store (同构同表)
  - 语义内容（需要模糊/相似搜索的文本）→ Qdrant Vector Store (生成embedding后存储)
  - 实体关系（NER提取的实体间关系）→ Neo4j Graph Store (创建节点和边)
  - 原始日志 → PostgreSQL Mid-term Log Store (所有数据的默认落地)
3. **多目标写入**: 同一条数据可以同时写入多个存储后端（如原始日志+事实+向量）

#### Scenario: 包含事实的语义文本写入

- **WHEN** 写入 "张三在华为工作，负责AI平台架构设计"
- **THEN** 系统：
  1. 写入 PG-Mid 作为原始日志
  2. 提取事实 (张三, 工作于, 华为) → PG-Fact
  3. 提取关系 (张三)-[WORKS_AT]->(华为) → Neo4j
  4. 生成embedding → Qdrant（用于语义搜索）

#### Scenario: 纯参数配置写入

- **WHEN** 写入 "系统超时设置: 30秒"
- **THEN** 系统：
  1. 写入 PG-Mid 作为原始日志
  2. 识别为 parameter 类型 → PG-Fact (结构化存储)

## MODIFIED Requirements

### Requirement: PromotionWorker 提升

原有 PromotionWorker 仅支持 vector + fact 提升路径，现增加 Neo4j 关系写入路径：

- 从 NLP 提取的关系三元组中提取实体关系
- 自动在 Neo4j 中创建/更新节点和关系

### Requirement: 写入API

`POST /api/v1/memory/write` 从"全部写 mid_term"变为"分析后自动路由到多层存储"。