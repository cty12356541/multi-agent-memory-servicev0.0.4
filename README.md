# Multi-Agent Memory Service v0.0.3

> [!WARNING]
> ### 📦 项目归档说明 (ARCHIVED)
> 本项目已正式归档并进入只读状态（不再进行后续迭代与维护）。
> 
> **归档原因**：
> 1. **早期探索原型**：本项目为早期探索多智能体（Multi-Agent）分层记忆中台的实验性系统，采用了 Redis（L1）+ PostgreSQL（L2）+ Qdrant/Neo4j（L3）四套独立存储与 DDD 分层架构。
> 2. **技术范式演进**：项目曾探索基于传统 NLP（HanLP/BiLSTM-CRF/jieba/TextRank）的规则化抽取与语义切分。随着现代轻量端侧小模型（SLM）的高精度原生结构化抽取、长上下文原生机制以及新一代轻量化 Agent 记忆框架（如 Mem0、LightRAG、自适应反思记忆）的成熟，原有重型数据库依赖和传统 NLP 管道已逐步过时且维护成本高。
> 3. 本项目完整保留所有 DDD 架构设计、后端服务、双端前端应用（Admin/User）及历史优化文档，封存作为技术探索与架构设计的参考归档。

> **版本**: v0.0.3 (Archived)  
> **状态**: 已归档 (ReadOnly)  
> **最后维护时间**: 2026-06

---
> 备注：本项目采用领域驱动设计（DDD）的理念，将核心业务放在域层，并通过值对象、领域服务与领域事件实现业务规则。

## 🚀 快速开始

### 环境要求

- Python >= 3.10
- Redis >= 6.0
- PostgreSQL >= 14
- Qdrant >= 1.10
- Neo4j >= 5.0

### 安装步骤

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 3. 启动依赖服务
# 请选择一种方式启动依赖栈：
# 使用 docker-compose（推荐在本地快速搭建完整栈）:
docker-compose up -d

# 或者使用 Makefile 进行开发环境启动:
make dev

# 4. 运行数据库迁移（需在仓库根目录执行）
powershell -NoProfile -File scripts/ops/migrate.ps1

# 5. 启动服务（需在仓库根目录；将 src 加入模块搜索路径）
# PowerShell: $env:PYTHONPATH="src"
# bash:       export PYTHONPATH=src
python -m uvicorn memory_service.main:app --reload
```

### 仓库目录（整理后）

| 路径 | 内容 |
|------|------|
| `src/memory_service/` | 后端主代码 |
| `scripts/ops/` | 启停、迁移、备份恢复 |
| `scripts/dev/` | OpenAPI 导出、连通性、调试脚本 |
| `scripts/db/` | 数据库初始化与维护 |
| `scripts/benchmarks/` | 压测、迭代优化相关脚本 |
| `scripts/integration/` | 联调、黑盒、各类集成测试脚本 |
| `tests/manual/` | 可单独运行的演示 / 手工检查脚本（非 pytest 收集） |
| `docs/reports/` | 测试报告与过程说明类文档 |

### 验证安装

```bash
# 健康检查
curl http://localhost:8000/api/v1/health

# 查看文档
open http://localhost:8000/docs
```

---

## 🎯 核心特性

### 1. 三层记忆架构

- **L1 短期记忆**: Redis，TTL 3600s
- **L2 中期日志**: PostgreSQL，事件日志
- **L3 长期知识**: 
  - 向量 (Qdrant): 语义搜索
  - 关系 (PostgreSQL): 结构化事实
  - 图谱 (Neo4j): 知识图谱

### 2. 极速通道 ⚡

简单问题 ≤ 100ms 响应：

```python
# 触发条件
- 问题长度 ≤ 20 字
- 关键词匹配命中缓存
- 向量相似度 ≥ 0.9
- 热点问题（查询频繁）

# 流程
关键词匹配 (10ms) → 向量检索 (50ms) → 重排 (20ms) → 返回 (≤ 100ms)
```

### 3. 智能路由

```
请求 → 快速判断 → 极速通道 (50% 覆盖)
        ↓ 失败
        标准通道 (LLM 编排)
```

### 4. 并发控制

- **LLM 并发**: max_concurrent=10
- **数据库并发**: max_concurrent=50
- **请求并发**: max_concurrent=100

### 5. 细粒度权限

- Token 权限: tk_read, tk_write, tk_rw, tk_admin
- 作用域: private, team, global
- 命名空间隔离: tenant/workspace[/team]/agent

---

## 📊 性能指标

### v0.0.3 目标

| 指标 | 目标值 | v0.0.2 | 提升 |
|------|--------|--------|------|
| 综合召回率 | ≥ 90% | - | 新增 |
| P50 延迟 | ≤ 500ms | - | - |
| P95 延迟 | ≤ 1500ms | - | - |
| 极速通道 P50 | ≤ 80ms | N/A | 新增 |
| 极速通道 P95 | ≤ 100ms | N/A | 新增 |
| 极速通道覆盖率 | ≥ 50% | N/A | 新增 |

---

## 📁 项目结构

```
src/memory_service/
├── core/                 # 核心基础设施 ✅
│   ├── config.py        # 配置管理
│   ├── constants.py     # 常量定义
│   ├── exceptions.py    # 异常定义
│   ├── security.py      # 安全工具
│   ├── concurrency.py   # 并发控制
│   ├── namespace.py     # 命名空间
│   ├── permissions.py   # 权限控制
│   └── logging.py       # 日志管理
├── api/                  # API 层 ⏸️
├── application/          # 应用服务层 🚧
│   └── orchestrator_v2.py
├── domain/               # 领域层 🚧
 │   ├── entities/         # 实体类
 │   ├── value_objects/   # 值对象
 │   ├── services/        # 领域服务接口
 │   └── events/          # 领域事件
├── services/            # 服务层 🚧
│   ├── fast_recall_service.py    # 极速召回 ✅
│   ├── router_service.py         # 智能路由 ✅
│   ├── request_interpreter_v2.py  # 请求解释器 ✅
│   └── ...
├── stores/              # 存储层 ⏸️
├── adapters/            # 适配器层 ⏸️
├── policies/            # 策略层 ⏸️
├── prompts/             # 提示词 🚧
│   └── improved_prompts.py       # 改进的提示词 ✅
├── workers/             # 后台任务 ⏸️
└── metrics/             # 指标收集 ⏸️
```

---

### 模块概览

- domain/value_objects: 定义不可变的领域值对象，用于跨聚合传递和表达业务规则中的核心数据结构。
- domain/services: 领域层的服务实现，封装复杂业务逻辑和跨实体的操作。
- domain/events: 领域事件，支持事件驱动的架构与异步处理。
- policies: 策略层，定义路由、认证、限流等策略及约束。
- workers: 后台任务处理，负责队列、任务调度与异步执行。
- metrics: 指标收集与暴露，帮助监控与优化系统性能。

---
## 🔑 API 端点

### 记忆服务 (Memory API)

- `POST /api/v1/memory` - 基础记忆查询
- `POST /api/v1/memory/extended` - 扩展记忆查询
- `POST /api/v1/memory/stream` - 流式响应（SSE）
- `GET /api/v1/memory/history` - 查询历史记忆
- `GET /api/v1/memory/{memory_id}` - 根据内存ID获取详细信息
- `DELETE /api/v1/memory/{memory_id}` - 删除指定记忆

### 认证服务 (Auth API)

- `POST /api/v1/auth/register` - 用户注册
- `POST /api/v1/auth/login` - 用户登录
- `POST /api/v1/auth/refresh` - 刷新令牌
- `GET /api/v1/auth/me` - 获取当前用户

### dashboard 仪表板 (Dashboard API)

- `GET /api/v1/dashboard/overview` - 仪表板概览
- `GET /api/v1/dashboard/requests` - 请求列表
- `GET /api/v1/dashboard/memory-activity` - 记忆活动
- `GET /api/v1/dashboard/metrics` - 指标与性能

### 管理服务 (Admin API)

- `GET /api/v1/admin/users` - 用户列表
- `POST /api/v1/admin/users` - 创建用户
- `GET /api/v1/admin/settings` - 系统设置
- `POST /api/v1/admin/settings` - 更新系统设置
---

## 🛠️ 开发指南

### 运行测试
> 说明：当前单元测试位于 tests/unit，集成测试位于 tests/integration。

```bash
# 单元测试
pytest tests/unit -v

# 集成测试
pytest tests/integration -v

# 测试覆盖率
pytest --cov=src/memory_service --cov-report=html
```

### 代码质量

```bash
# 格式化
black src/

# Lint
ruff check src/

# 类型检查
mypy src/

# 运行全部检查
make check
```

---

## 📈 性能优化

### 已实施优化

1. **极速通道** - 简单问题 10x 速度提升
2. **并行召回** - 5 层存储并发查询
3. **连接池** - 数据库连接复用
4. **HNSW 索引** - 向量搜索快 10x
5. **LLM 缓存** - 减少 60% 调用
6. **结果缓存** - 极速通道 5 分钟 TTL

### 待评估优化

- 向量量化（精度 vs 速度权衡）
- 结果缓存（缓存一致性）
- 异步写入（降低写延迟）
- CDN 静态资源（前端优化）

---

## 📚 文档

- [项目结构](01_PROJECT_STRUCTURE.md)
- [信息流规划](02_INFORMATION_FLOW.md)
- [实施指南](03_IMPLEMENTATION_GUIDE.md)
- [代码完成清单](04_CODE_COMPLETION_CHECKLIST.md)
- [验收标准](05_ACCEPTANCE_CRITERIA.md)
- [实施进度](PROGRESS.md)

---

## 🔧 配置说明

### 核心配置

| 配置文件 | 说明 |
|---------|------|
| `.env` | 环境变量（敏感信息） |
| `configs/defaults.json` | 默认配置 |
| `configs/service.json` | 服务基础配置 |
| `configs/llm.json` | LLM 配置 |
| `configs/orchestration.json` | 编排参数（含极速通道） |

### 极速通道配置

```json
{
  "fast_path_enabled": true,
  "fast_path_max_query_length": 20,
  "fast_path_min_confidence": 0.9,
  "fast_path_cache_ttl_seconds": 300
}
```

---

## 🐳 Docker 部署

```bash
# 构建镜像
docker build -t memory-service:v0.0.3 .

# 运行服务
docker-compose up -d

# 查看日志
docker-compose logs -f memory-service
```

---
注：本仓库现已包含基础设施配置，包括 Dockerfile、docker-compose.yml、Makefile、.gitignore，以及持续集成（CI）配置。开发与部署可通过 docker-compose 进行快速验证，也可使用 make dev 启动开发环境。

## 📞 支持

- 查看 [PROGRESS.md](PROGRESS.md) 了解最新进度
- 查看 [05_ACCEPTANCE_CRITERIA.md](05_ACCEPTANCE_CRITERIA.md) 了解验收标准
- 查看问题：`[FIXME]` 标记

---

**版本**: v0.0.3  
**创建日期**: 2026-04-15  
**最后更新**: 2026-04-15
