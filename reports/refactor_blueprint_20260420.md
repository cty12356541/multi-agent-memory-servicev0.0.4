# Multi-Agent Memory Service v0.0.4 重构蓝图

## 1. 报告目标

本文档基于当前仓库的实际实现状态、代码结构、接口契约、测试结果和目录布局，给出一版“按目录和模块拆分”的重构蓝图。

报告重点回答 3 个问题：

1. 当前项目为什么需要重构。
2. 每个目录/模块具体存在哪些问题。
3. 每个问题应该如何改，按什么顺序推进。

本报告的目标不是泛泛而谈“代码要更优雅”，而是帮助项目从“功能堆叠式原型”演进为“可持续迭代的工程化服务”。

---

## 2. 当前项目总体判断

### 2.1 当前状态定位

当前项目已经具备较完整的业务愿景：

- 多层记忆存储
- NLP 结构化处理
- 多路召回
- 快速路径
- 多存储后端
- 后台 worker
- 前后端联动
- 管理和鉴权接口

但从工程落地角度看，当前实现仍处于“高复杂原型态”，主要特征是：

- 目录分层看起来完整，但运行时依赖关系并未真正按层收敛。
- 新旧实现并存，模块之间存在明显契约漂移。
- API 层、service 层、store 层都有重复初始化和重复配置解析。
- 测试体系与当前代码状态不一致，甚至存在历史版本路径污染。
- fallback 机制很多，但环境语义和运行保障不清晰。

### 2.2 核心判断

当前项目最需要解决的不是单点 bug，而是以下 4 类系统性问题：

1. 依赖注入与生命周期管理混乱。
2. 模块间接口契约没有稳定下来。
3. 测试、导入路径、打包方式彼此不一致。
4. 业务主链路存在重复实现和伪并发问题。

---

## 3. 重构总原则

在进入目录级蓝图之前，建议先统一以下重构原则：

### 3.1 单一装配入口

整个服务的 stores、adapters、services、workers 必须通过一个统一 container 进行创建和持有，避免：

- 在 `main.py` 初始化一套
- 在 API 请求里再创建一套
- 在测试里再自己拼一套

### 3.2 分层边界明确

建议明确 5 层边界：

- `api`：HTTP 协议层，只做协议转换、鉴权、响应组装
- `application/services`：用例编排层，只编排业务流程
- `domain`：核心模型、规则、策略接口
- `infrastructure`：存储、外部后端、embedding/rerank、worker 实现
- `shared/core`：配置、异常、日志、安全、权限、通用工具

### 3.3 契约优先于实现

先稳定接口契约，再重写实现。否则很容易出现：

- 测试写的是旧接口
- service 调的是半新半旧接口
- store 返回值与调用方预期不一致

### 3.4 可观测性优先于 fallback

当前项目大量使用 fallback 到内存模式，但如果没有明确日志、指标和环境约束，这会造成“服务看似正常，实际没有真实持久化”的风险。

建议 fallback 必须满足：

- 明确仅允许在 dev/test 环境启用
- 启动日志明确打印当前模式
- 指标里可看见 fallback 命中次数
- 生产环境默认 fail fast

---

## 4. 目录级重构蓝图

## 4.1 `src/memory_service/main.py`

### 当前问题

- 启动时直接在 `lifespan` 内手工组装 stores 和 workers。
- 这里创建的依赖并没有通过统一容器暴露给 API 层。
- 后续请求处理中，其他模块又会通过全局单例重新获取 stores。
- `validate_config` 与各个 store 的 fallback 设计思路冲突。

### 分析原因

`main.py` 当前承担了过多职责：

- 启动入口
- 配置校验
- 依赖装配
- worker 注册
- 路由注册
- 请求日志中间件

这会让应用启动逻辑逐渐变成“大型 God Object”，难以测试、难以替换、难以按环境切换。

### 改进措施

建议拆成以下模块：

- `src/memory_service/bootstrap/app_factory.py`
  - 负责创建 FastAPI app
- `src/memory_service/bootstrap/container.py`
  - 负责实例化 config、stores、adapters、services、workers
- `src/memory_service/bootstrap/lifespan.py`
  - 负责启动和关闭资源
- `src/memory_service/bootstrap/middleware.py`
  - 负责注册日志、trace、异常、CORS 等中间件

### 具体改法

1. 在 container 中集中创建：
   - config
   - auth service
   - stores
   - embedding adapter
   - reranker
   - recall service
   - write service
   - worker manager
2. FastAPI `app.state.container = container`
3. API 层通过依赖函数从 `request.app.state.container` 取 service
4. `validate_config` 改为分环境：
   - dev/test：允许 fallback
   - staging/prod：关键依赖缺失直接失败

---

## 4.2 `src/memory_service/api/`

### 当前问题

- `routes.py` 里既做协议处理，又做 store 初始化、embedding 初始化、fast path 路由、标准召回、配置文件路径扫描。
- `auth_routes.py` 自带 `/api/v1` 前缀，测试里又重复挂前缀，导致集成测试 404。
- `nlp_routes.py` 存在直接实例化 NLP 处理类的问题，和主容器没有打通。
- schema 定义分散，memory API 与 NLP API 之间边界不够清楚。

### 分析原因

API 层目前已经越权到了应用层和基础设施层，典型表现是：

- 请求期间读配置文件
- 请求期间构造 adapter
- 请求期间决定底层后端装配

这会导致：

- 每次请求重复消耗资源
- API 逻辑越来越难测
- 业务编排分散在路由函数中

### 改进措施

建议将 `api/` 拆分为以下职责：

- `api/routers/`
  - 每个 router 只保留 HTTP 协议处理
- `api/schemas/`
  - 按领域拆分 request/response schema
- `api/dependencies.py`
  - 只负责获取容器中的服务实例
- `api/presenters/`
  - 负责把 domain/application 结果转成 API 响应

### 具体改法

建议拆为：

- `api/routers/memory_read.py`
- `api/routers/memory_write.py`
- `api/routers/auth.py`
- `api/routers/admin.py`
- `api/routers/dashboard.py`
- `api/routers/nlp.py`

并统一前缀策略：

- 方案 A：router 内不带 `/api/v1`，挂载时统一加
- 方案 B：router 内带完整前缀，挂载时不再额外加

推荐方案 A，因为更利于测试和版本迁移。

### 对 `routes.py` 的专项改造

当前 `routes.py` 应拆出：

- `MemoryRecallUseCase`
- `FastPathDecisionService`
- `MemoryResponsePresenter`

路由中只保留：

1. 参数校验
2. 调用 use case
3. 返回响应

---

## 4.3 `src/memory_service/services/`

### 当前问题

- `recall_service_v2.py`、`fast_recall_service.py`、`router_service.py` 有较强重复和交叉依赖。
- `write_router.py` 既做路由，又做适配，又做 embedding，又做异步写扩散。
- service 层里混着 application service、domain policy orchestration、基础设施调用。
- 一些方法调用契约已经失真，例如把实例方法当类方法调用。

### 分析原因

这是当前项目最需要重构的目录。它反映出项目从“单体直写逻辑”逐渐膨胀为“多路流程编排”，但没有完成服务拆层。

现在的 `services/` 实际混在一起的内容包括：

- 用例编排
- 存储聚合
- 路由决策
- 数据格式转换
- 外部能力调用
- 补丁式修复逻辑

### 改进措施

建议把 `services/` 重构成以下子目录：

- `application/use_cases/`
- `application/read_pipeline/`
- `application/write_pipeline/`
- `application/auth/`
- `application/workers/`

保留 `services/` 仅作为兼容层或逐步迁移层，最终删除。

### 模块级蓝图

#### A. `recall_service_v2.py`

问题：

- 名义并行，实际串行等待
- NLP 分析、层级召回、结果合并、后处理都在一个类里
- 与 `FastRecallService` 有能力重叠

改法：

- 拆分为：
  - `query_analysis_service.py`
  - `layer_retrievers/short_term.py`
  - `layer_retrievers/mid_term.py`
  - `layer_retrievers/vector.py`
  - `layer_retrievers/relational.py`
  - `layer_retrievers/graph.py`
  - `result_merger.py`
  - `result_postprocessor.py`
  - `memory_recall_use_case.py`

并发改造：

- 使用 `asyncio.TaskGroup` 或 `asyncio.gather`
- 显式维护 `layer -> task`
- 每层独立 timeout
- 每层失败不影响全局，但必须记录 degradation 信息

#### B. `fast_recall_service.py`

问题：

- 依赖的 Redis/Qdrant 接口与当前 store 实现不一致
- 与标准召回形成双套检索体系
- 当前更像“独立系统”，不是标准召回的策略分支

改法：

- 将 fast path 下沉为 `read_pipeline` 的一个策略
- 定义统一检索接口：
  - `KeywordIndexGateway`
  - `VectorSearchGateway`
  - `RecallCacheGateway`
- fast path 只负责：
  - 候选判断
  - 缓存命中
  - 快速 keyword + vector 召回
  - 轻量结果评分

不要再单独依赖未定义的 Redis API。

#### C. `router_service.py`

问题：

- 现在既像 query classifier，又像 fast path orchestrator
- 统计信息也保存在类里，不适合多实例环境

改法：

- 把路由决策能力拆成：
  - `request_classifier.py`
  - `fast_path_policy.py`
  - `route_metrics_recorder.py`

`router_service.py` 最终只保留一个 facade，或删除。

#### D. `write_router.py`

问题：

- 单文件职责过多
- 写入扩散、格式转换、存储路由、embedding 生成、CRUD 分发全部挤在一起
- 配置解析重复
- “后台任务”并没有真正后台化

改法：

- 拆成：
  - `write_pipeline/memory_write_use_case.py`
  - `write_pipeline/routing_policy.py`
  - `write_pipeline/memcube_mapper.py`
  - `write_pipeline/async_projection_dispatcher.py`
  - `write_pipeline/write_result_aggregator.py`

写入流程改为：

1. 先同步写最关键的事实来源层
   - mid-term log
2. 生成统一事件
   - `MemoryWrittenEvent`
3. 异步投影到：
   - Redis
   - Qdrant
   - Neo4j
   - Fact store
4. 每个投影幂等
5. 支持失败重试和死信记录

---

## 4.4 `src/memory_service/stores/`

### 当前问题

- `stores/__init__.py` 内部通过模块级 `_instances` 维护全局单例。
- store 本身既承担真实后端访问，又承担内存 fallback。
- store 对外暴露的方法不统一，不同调用方预期不同。
- 真实存储接口与 fast path/写入链路所需接口不一致。

### 分析原因

当前 store 目录是“面向实现堆叠”的，而不是“面向契约设计”的。

典型现象：

- Redis store 更像 KV + fallback 容器
- Fast path 又把它当缓存、倒排索引和 hash 存储一起用
- Qdrant search 返回 dict，但上游把它当对象

### 改进措施

建议把 `stores/` 分为两层：

- `infrastructure/stores/`
  - 真实后端实现
- `application/gateways/`
  - 稳定的业务契约接口

### 具体改法

#### A. `stores/__init__.py`

问题：

- 模块级全局单例会污染测试，增加隐式状态

改法：

- 删除 `_instances`
- 由 container 统一持有实例
- `get_*_store()` 改为容器注入，不再做模块级工厂

#### B. `short_term/redis_store.py`

问题：

- 业务调用方依赖的 `exists/setex/zrevrange/hgetall/build_inverted_index_for_memory` 等接口并不完整
- 回退内存模式和真实 Redis 模式混在一个类里，职责模糊

改法：

- 拆为：
  - `redis_kv_store.py`
  - `redis_keyword_index_store.py`
  - `memory_fallback_store.py`
- 明确 3 类契约：
  - cache
  - keyword index
  - short-term memory store

#### C. `long_term_vector/qdrant_store.py`

问题：

- 返回数据结构和上层预期不一致
- 搜索结果没有统一 DTO

改法：

- 定义统一 `VectorHit` DTO
- `search()` 明确返回 `list[VectorHit]`
- payload 字段命名统一
- 把 metadata 中常用字段规范化

#### D. `long_term_relational/postgres_fact_store.py`

问题：

- `table` 字符串分发表现出抽象层次不稳定
- 事实存储接口仍偏“通用表操作”

改法：

- 改为面向领域接口：
  - `upsert_fact`
  - `query_facts`
  - `delete_fact`
- 把 `"facts"` 这种 magic string 移除

#### E. `long_term_graph/neo4j_store.py`

问题：

- 图节点/边的创建接口仍较低层
- 上层自己处理实体名到 node_id 的映射

改法：

- 图存储层支持更高层接口：
  - `upsert_entities`
  - `upsert_relations`
  - `query_subgraph`
- 让 store 自己处理 merge key 和幂等逻辑

---

## 4.5 `src/memory_service/domain/`

### 当前问题

- `domain/entities` 虽然定义了很多模型，但与测试、service 调用契约不一致。
- domain 模型和具体实现细节耦合较重。
- 一部分模型偏“展示结果 DTO”，一部分偏“核心领域实体”，边界不清。

### 分析原因

当前 domain 目录已经具备较好的抽象基础，但没有完成“领域模型稳定化”。因此出现：

- 测试按旧构造方式实例化
- service 按新结构调用
- store 序列化/反序列化又依赖另一套字段约定

### 改进措施

建议重新梳理 domain 模型层次：

- `domain/models/`
  - 纯领域实体
- `domain/value_objects/`
  - 不可变值对象
- `domain/events/`
  - 领域事件
- `domain/policies/`
  - 纯规则接口

### 具体改法

#### A. `domain/entities/memory.py`

问题：

- `MemoryBlock` 既像领域对象，又像 API 返回对象
- `WriteResult` 与测试期望差异明显

改法：

- 区分：
  - `MemoryRecord`：存储领域实体
  - `RecallResultItem`：召回结果对象
  - `WriteOutcome`：写入结果对象

不要再让一个 dataclass 同时承担多种语义。

#### B. `domain/value_objects/`

问题：

- 设计方向是对的，但暴露和测试引用未收敛

改法：

- 稳定导出入口
- 为每个 VO 补充最小契约测试
- 确保所有 value object 都能被上层直接导入，不依赖历史路径

---

## 4.6 `src/memory_service/core/`

### 当前问题

- `config.py` 较大，承担了配置模型、文件加载、环境变量替换、默认值应用等多重职责。
- `security.py`、`permissions.py`、`namespace.py` 具备基础能力，但与 auth 和 API 的契约仍有重复。
- 一部分核心模块在测试中已有明显契约漂移。

### 分析原因

`core/` 已经逐渐变成“所有无法归类代码的容器目录”，后续容易继续膨胀。

### 改进措施

建议把 `core/` 重新归整为：

- `shared/config/`
- `shared/security/`
- `shared/logging/`
- `shared/errors/`
- `shared/namespace/`

### 具体改法

#### A. `config.py`

问题：

- 目前是全能型配置模块
- 上层还会绕过它，直接扫描配置文件

改法：

- 拆成：
  - `config/models.py`
  - `config/loader.py`
  - `config/resolver.py`
  - `config/validators.py`
- 禁止业务层再手动扫 `configs/*.json`

#### B. `security.py`

问题：

- 基础能力本身可用，但调用方期望不一致

改法：

- 为 JWT、密码、API key 增加明确 facade
- auth service 只能通过 facade 调用
- 补充统一测试

---

## 4.7 `src/memory_service/metrics/`

### 当前问题

- 指标接口和测试预期不一致。
- `MetricsCollector` 目前更像聚合器，没有形成统一埋点入口。
- 服务内部的降级、fallback、召回层延迟、写入投影结果并没有完整进入指标体系。

### 分析原因

当前 metrics 更偏“后补式统计类”，还没成为真正的可观测性组件。

### 改进措施

建议拆为：

- `metrics/request_metrics.py`
- `metrics/recall_metrics.py`
- `metrics/write_metrics.py`
- `metrics/fallback_metrics.py`
- `metrics/collector.py`

### 具体改法

- 统一 record API
- 所有 use case 都通过 collector 记录
- 增加关键指标：
  - fast path 命中率
  - fallback 命中率
  - 每层召回耗时
  - 每层召回结果数
  - 写入投影成功率
  - worker backlog

---

## 4.8 `src/memory_service/workers/`

### 当前问题

- worker 启动依赖是在 `main.py` 里手工注册。
- worker 与业务服务、store、策略配置耦合较重。
- 缺少统一任务模型、失败重试和监控。

### 分析原因

当前 worker 更接近“应用启动时附带的后台循环任务”，而不是“可管理的后台作业系统”。

### 改进措施

建议重构为：

- `application/workers/definitions.py`
- `application/workers/scheduler.py`
- `application/workers/jobs/`

### 具体改法

- 每个 worker 接收稳定的 use case 接口，而不是直接操纵多个 store
- worker manager 只负责启动/停止和健康检查
- 每个 worker 增加：
  - 周期配置
  - 上次成功时间
  - 上次失败原因
  - 连续失败次数

---

## 4.9 `src/nlp/`

### 当前问题

- NLP 子系统相对独立，但与 memory service 的调用方式还不稳定。
- `QueryProcessor`、`PostProcessor` 的实例化方式在上层被误用。
- `StructuredMemoryGenerator` 既做 NLP 调用，又做情感规则、时间抽取、关系 enrich。

### 分析原因

`src/nlp` 目前已经接近一个“独立库”，但仍缺少稳定的服务边界。

### 改进措施

建议将其当成独立子域对待：

- `nlp/engines/`
- `nlp/processors/`
- `nlp/pipelines/`
- `nlp/schemas/`

### 具体改法

#### A. `query_processor.py`

- 保持实例化调用
- 提供 Facade：
  - `NLPQueryAnalysisService.analyze(query)`

#### B. `post_processor.py`

- 改成纯函数风格或显式实例方法风格，二选一
- 不允许上层再直接静态调用实例方法

#### C. `structured_memory_generator.py`

- 拆出：
  - `sentiment_analyzer.py`
  - `temporal_extractor.py`
  - `relation_enricher.py`
  - `memcube_builder.py`

---

## 4.10 `tests/`

### 当前问题

- `tests/conftest.py` 仍指向 `v0.0.3` 源码路径，严重污染当前测试环境。
- unit test、integration test、manual test 的边界不清。
- 当前测试里有大量旧契约，已经不代表现有代码。
- 覆盖率配置存在，但实际测试常常没有采集到当前代码。

### 分析原因

测试体系已经落后于项目演进速度，属于“历史包袱 + 迁移未完成”状态。

### 改进措施

先重建测试金字塔，再逐步补覆盖。

### 具体改法

建议测试结构调整为：

- `tests/unit/`
  - 纯领域对象、纯策略、纯工具函数
- `tests/contracts/`
  - store 接口契约测试
- `tests/application/`
  - recall/write/auth use case 测试
- `tests/integration/`
  - 基于 test container 或 docker compose 的真实后端集成测试
- `tests/e2e/`
  - API 级端到端测试
- `tests/manual/`
  - 保留人工脚本，但不纳入 CI

### 优先修复项

1. 立即删除 `tests/conftest.py` 中对 `v0.0.3` 的路径注入。
2. 统一当前仓库的 `src` 导入方式。
3. 修复 router 前缀重复问题。
4. 删除明显依赖旧接口的测试，或移动到 `tests/legacy/`。
5. 先补契约测试，再补业务流程测试。

---

## 4.11 `configs/`

### 当前问题

- 当前存在配置文件删改历史，新旧配置结构混杂。
- 业务代码里还在手动扫描配置路径。
- embedding/policies/orchestration 配置缺少统一读取入口。

### 分析原因

配置系统没有完成“单一事实来源”建设，导致：

- 每个模块都能自己找配置
- 路径解析逻辑不断复制

### 改进措施

- 所有配置只允许通过 `Config` 或 `ConfigProvider` 获取
- 明确环境覆盖优先级
- 配置分层：
  - service config
  - backend config
  - policy config
  - feature flags

### 推荐目录

- `configs/base/`
- `configs/dev/`
- `configs/test/`
- `configs/prod/`

---

## 4.12 `scripts/`

### 当前问题

- 当前脚本数量多，类型混杂。
- 诊断、调试、验证、临时实验、正式集成测试脚本放在一起。
- 很难分辨哪些是项目资产，哪些是排障遗留。

### 分析原因

脚本目录已经承担了“测试缺口填补器”的角色，说明主工程里的可测试性和可观测性不足。

### 改进措施

建议重新分组：

- `scripts/dev/`
- `scripts/diagnostics/`
- `scripts/benchmarks/`
- `scripts/data_migration/`
- `scripts/manual_verification/`

### 具体改法

- 所有临时脚本先清点
- 能转成测试的转成测试
- 能转成运维命令的转成正式工具
- 不能长期保留的移入 `scripts/archive/`

---

## 4.13 `frontend-admin/` 与 `frontend-user/`

### 当前问题

- 前端与后端 API 的契约可能仍在变化中。
- 当前仓库里已经有接口层改动痕迹，但缺乏明确版本锁定策略。

### 分析原因

如果后端还在大规模重构 API，而前端直接跟着当前接口开发，后续返工成本会较高。

### 改进措施

- 先冻结一版 API 契约
- 增加 OpenAPI 导出流程
- 前端统一基于生成类型访问 API
- 把“实验性接口”和“稳定接口”分开

---

## 5. 目标目录结构建议

下面给出一版推荐结构，不要求一步到位，但建议作为迁移目标。

```text
src/
  memory_service/
    bootstrap/
      app_factory.py
      container.py
      lifespan.py
      middleware.py

    api/
      routers/
        auth.py
        memory_read.py
        memory_write.py
        admin.py
        dashboard.py
        nlp.py
      schemas/
        auth.py
        memory_read.py
        memory_write.py
        nlp.py
      presenters/
        memory_presenter.py
      dependencies.py
      errors.py

    application/
      use_cases/
        memory_recall.py
        memory_write.py
        auth_login.py
        auth_register.py
      read_pipeline/
        query_analysis_service.py
        result_merger.py
        result_postprocessor.py
        fast_path_policy.py
        layer_retrievers/
          short_term.py
          mid_term.py
          vector.py
          relational.py
          graph.py
      write_pipeline/
        memory_write_use_case.py
        routing_policy.py
        async_projection_dispatcher.py
        memcube_mapper.py
      gateways/
        short_term_store.py
        vector_store.py
        fact_store.py
        graph_store.py
        embedding_gateway.py
        rerank_gateway.py
      workers/
        scheduler.py
        jobs/
          promotion.py
          cleanup.py
          summarization.py

    domain/
      models/
        memory_record.py
        recall_result_item.py
        write_outcome.py
      value_objects/
      events/
      policies/

    infrastructure/
      stores/
        redis/
        postgres/
        qdrant/
        neo4j/
      adapters/
        embedding/
        rerank/

    shared/
      config/
      security/
      logging/
      errors/
      namespace/

    main.py

  nlp/
    engines/
    processors/
    pipelines/
    schemas/
```

---

## 6. 分阶段实施路线

## 第一阶段：止血和收敛

### 目标

让项目重新具备“可导入、可测试、可定位问题”的基础。

### 必做项

1. 修复 `tests/conftest.py` 的历史路径污染。
2. 统一 router 前缀策略。
3. 建立 container，停止 API 层请求内初始化 store/adapter。
4. 修复 `recall_service_v2` 的实例方法误调用和伪并发。
5. 统一 Redis/Qdrant store 返回契约。
6. 统一 auth service、security、测试契约。

### 预期产出

- 当前仓库可直接导入
- unit/contract 测试可稳定运行
- 核心 API 不再 404 或因导入错位而误判

---

## 第二阶段：主链路重构

### 目标

重构读写主路径，使其具备稳定的模块边界。

### 必做项

1. recall pipeline 拆分。
2. write pipeline 拆分。
3. fast path 下沉为标准召回策略。
4. worker 改为 use case 驱动。
5. store 从全局单例迁移到 container 管理。

### 预期产出

- 召回链路可单独测试
- 写入投影可单独测试
- fallback 和 degradation 能进入指标系统

---

## 第三阶段：工程化增强

### 目标

提高 CI 可靠性、线上可观测性和多环境稳定性。

### 必做项

1. 加真实后端集成测试。
2. 加 fallback 指标和 backend health dashboard。
3. 固化 OpenAPI 生成和前端类型同步。
4. 清理脚本目录和历史兼容层。

### 预期产出

- 项目具备稳定交付能力
- 前后端联调成本明显下降
- 故障定位成本下降

---

## 7. 优先级排序

### P0：必须先做

- 测试路径污染修复
- 包导入与开发运行方式统一
- API 前缀策略统一
- recall/write/store 关键契约统一
- 容器化依赖注入

### P1：建议紧接着做

- recall pipeline 拆分
- write pipeline 拆分
- fast path 并入标准读链路
- worker 规范化
- metrics 统一入口

### P2：中期优化

- frontends 契约冻结
- 配置分环境治理
- 脚本目录治理
- 全链路 observability

---

## 8. 最终目标状态

完成上述重构后，项目应达到以下状态：

- 启动入口简单，依赖装配单一
- API 层不再直接创建底层资源
- 读写链路清晰可测
- fallback 可控可观测
- 测试不再依赖历史版本路径
- 存储接口稳定，调用方不再猜测返回结构
- NLP 子系统通过明确接口接入主服务
- 前后端围绕稳定 API 协作

---

## 9. 一句话总结

这个项目的重构重点不是“把代码拆得更细”，而是“先把运行时依赖、接口契约、测试环境和主业务链路统一起来”。只要这四件事做对，后续无论是继续增强 NLP、扩展多存储策略，还是做前端联动和性能优化，都会顺很多。

