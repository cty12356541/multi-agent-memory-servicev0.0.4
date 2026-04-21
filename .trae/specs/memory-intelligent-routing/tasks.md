# Tasks

## Phase 1: 写入时自动智能路由（核心）

- [x] Task 1: 创建 WriteRouter 写入路由器
  - [x] 1.1: 在 `src/memory_service/services/` 下创建 `write_router.py`
  - [x] 1.2: 实现 `WriteRouter.analyze_and_route(data)` — 基于classify_mem_type + NLP结果判断数据特征
  - [x] 1.3: 实现路由规则映射: parameter/knowledge → PG-Fact, event/preference → Qdrant, 关系三元组 → Neo4j
  - [x] 1.4: 实现 `WriteRouter.route_write(data, stores)` — 多目标并行写入（原始日志 + 分类路由）
  - [x] 1.5: 为写入到 Qdrant 的内容自动调用 embedding_adapter 生成向量

- [x] Task 2: 集成 WriteRouter 到写入API
  - [x] 2.1: 修改 `src/memory_service/api/routes.py` 的 `write_memory()` — 调用 WriteRouter 替代直接写 mid_term
  - [x] 2.2: 确保向后兼容 — 无NLP分析结果时仍走原有 mid_term 写入路径
  - [x] 2.3: 添加路由日志 — 记录每次写入的路由决策（写到了哪些存储层）

- [x] Task 3: 补全 PromotionWorker 的 Neo4j 路径
  - [x] 3.1: 修改 `src/memory_service/workers/promotion_worker.py` — 从关系三元组提取实体关系写入 Neo4j
  - [x] 3.2: 实现节点去重 — 已存在的实体不重复创建，只更新关系

## Phase 2: 长文本分层分析与对话优化

- [x] Task 4: 创建 ConversationAnalyzer 对话分析器
  - [x] 4.1: 在 `src/memory_service/services/` 下创建 `conversation_analyzer.py`
  - [x] 4.2: 实现对话格式检测 — 识别 "用户:/助手:" "User:/Assistant:" 等交替模式
  - [x] 4.3: 实现逐轮拆分 — 将对话文本按轮次拆分为独立的 (user_msg, assistant_msg) 对
  - [x] 4.4: 实现上下文关联 — 记录轮次间的语义演进（topic_drift, intent_change）

- [x] Task 5: 创建 HierarchicalSummarizer 层次化摘要器
  - [x] 5.1: 在 `src/memory_service/services/` 下创建 `hierarchical_summarizer.py`
  - [x] 5.2: 实现chunk级摘要 — 对每个chunk生成简短摘要（复用 PostProcessor.extractive_summary）
  - [x] 5.3: 实现文档级摘要 — 聚合所有chunk摘要生成全局摘要
  - [x] 5.4: 集成到 StructuredMemoryGenerator — generate() 方法中自动调用摘要生成

- [x] Task 6: 增强分块关联性
  - [x] 6.1: 修改 StructuredMemoryGenerator — 为每个 MemCube 添加 parent_doc_id 和 chunk_index 字段
  - [x] 6.2: 修改写入流程 — 文档级摘要写入 Redis 短期记忆，chunk 写入 PG 中期日志
  - [x] 6.3: 实现从文档摘要追溯到具体chunk的查询能力

## Phase 3: 集成测试验证

- [x] Task 7: 端到端集成测试
  - [x] 7.1: 测试长文本输入 → 自动分块 → 分层存储 → 分次召回
  - [x] 7.2: 测试对话输入 → 轮次识别 → 上下文关联 → 对话历史召回
  - [x] 7.3: 测试混合数据写入 → 自动路由 → 多存储层验证
  - [x] 7.4: 验证路由日志输出（每次写入的路由决策可见）

# Task Dependencies
- Task 2 depends on Task 1
- Task 3 is independent (can parallel with Task 1-2)
- Task 5 depends on Task 4 (conversation analysis informs summary strategy)
- Task 6 depends on Task 5
- Task 7 depends on all previous tasks
