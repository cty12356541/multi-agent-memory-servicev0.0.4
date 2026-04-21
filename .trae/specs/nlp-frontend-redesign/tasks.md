# NLP 内核驱动前后端重构任务列表

## 任务概述

基于 NLP（HanLP）内核重新设计前后端 API，需要：
1. 创建后端 NLP 相关路由和数据模型
2. 重构前端 API 调用层
3. 创建前端 NLP 相关 Hooks
4. 更新前端组件以适配新 API

## Task Dependencies
- Task 2 依赖 Task 1
- Task 3 依赖 Task 1、Task 2
- Task 4、Task 5 可并行开发
- Task 6 依赖 Task 3、Task 4、Task 5

## Tasks

### Task 1: 后端 NLP Routes 创建
- [x] 1.1 创建 `src/memory_service/api/nlp_routes.py` - NLP 路由模块
  - POST `/api/v1/nlp/process` - 文本结构化处理
  - POST `/api/v1/nlp/query` - 查询处理
  - POST `/api/v1/nlp/chunk` - 语义分块
  - POST `/api/v1/nlp/filter` - 多维度过滤
  - POST `/api/v1/nlp/stream` - 流式处理
- [x] 1.2 创建 `src/memory_service/api/nlp_schemas.py` - NLP 数据模型
  - NLPProcessRequest/Response
  - NLPQueryRequest/Response
  - NLPChunkRequest/Response
  - NLPFilterRequest/Response
  - NLPStreamEvent
- [x] 1.3 更新 `src/memory_service/api/routes.py` - 记忆路由
  - 添加 MemCube 相关端点
  - 更新现有端点适配 MemCube
- [x] 1.4 更新 `src/memory_service/main.py` - 注册新路由
  - 引入 nlp_router
  - 添加 NLP 引擎健康检查

### Task 2: 前端 API 层重构
- [x] 2.1 创建 `frontend-user/src/api/nlp.ts` - NLP API 调用
  - processNLP(text) - 文本结构化处理
  - processQuery(query) - 查询处理
  - chunkText(text, options) - 语义分块
  - buildFilter(filters) - 多维度过滤
  - streamNLP(text, handlers) - 流式处理
- [x] 2.2 创建 `frontend-user/src/api/memcube.ts` - MemCube API 调用
  - storeMemCube(memcube) - 存储记忆
  - recallMemCube(query, filters) - 检索记忆
  - getMemCube(id) - 获取单个
  - deleteMemCube(id) - 删除记忆
- [x] 2.3 更新 `frontend-user/src/api.ts` - 移除旧端点
  - 移除 chat/query
  - 移除 memory/stream
  - 添加新的 NLP 和 MemCube 方法

### Task 3: 前端 NLP Hooks 创建
- [x] 3.1 创建 `frontend-user/src/hooks/useNLP.ts` - NLP 处理 Hook
  - process() - 文本结构化处理
  - query() - 查询处理
  - chunk() - 语义分块
  - stream() - 流式处理
- [x] 3.2 创建 `frontend-user/src/hooks/useMemCube.ts` - 记忆管理 Hook
  - store() - 存储记忆
  - recall() - 检索记忆
  - get() - 获取单个
  - remove() - 删除记忆
- [x] 3.3 创建 `frontend-user/src/hooks/useStream.ts` - 流式处理 Hook
  - nlp() - 流式 NLP 处理
  - 事件处理状态管理

### Task 4: 前端用户界面更新
- [x] 4.1 更新 `frontend-user/src/App.tsx` - 主应用
  - 添加 NLP 处理状态展示
  - 适配新的 API 调用方式
- [x] 4.2 创建 `frontend-user/src/components/NLPPanel.tsx` - NLP 处理面板
  - 显示实体、关系、关键词
  - 显示时间信息
- [x] 4.3 更新 `frontend-user/src/components/MemoryPanel.tsx` - 记忆面板
  - 适配 MemCube 数据模型
  - 显示记忆类型、敏感度等

### Task 5: 前端管理界面更新
- [x] 5.1 更新 `frontend-admin/src/api.ts` - 管理端 API
  - 添加 NLP 健康状态接口
- [x] 5.2 更新 `frontend-admin/src/App.tsx` - 管理主应用
  - 集成 NLP 引擎状态展示

### Task 6: 集成测试
- [x] 6.1 创建集成测试脚本验证完整流程
  - NLP 处理流程测试
  - MemCube 存储检索测试
  - SSE 流式处理测试
