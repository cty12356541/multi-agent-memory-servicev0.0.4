# NLP 内核驱动前后端重构检查清单

## 后端 NLP Routes 实现检查

- [x] nlp_routes.py 文件创建完成
- [x] NLPProcessRequest/Response 模型定义正确
- [x] NLPQueryRequest/Response 模型定义正确
- [x] NLPChunkRequest/Response 模型定义正确
- [x] NLPFilterRequest/Response 模型定义正确
- [x] NLPStreamEvent 事件类型定义完整
- [x] POST /api/v1/nlp/process 端点实现正确
- [x] POST /api/v1/nlp/query 端点实现正确
- [x] POST /api/v1/nlp/chunk 端点实现正确
- [x] POST /api/v1/nlp/filter 端点实现正确
- [x] POST /api/v1/nlp/stream 端点实现正确
- [x] MemCube 相关端点实现正确
- [x] 新路由已在 main.py 中注册
- [x] NLP 引擎健康检查已添加

## 前端 API 层检查

- [x] frontend-user NLP API 文件创建完成
- [x] frontend-user MemCube API 文件创建完成
- [x] processNLP 函数正确调用后端
- [x] processQuery 函数正确调用后端
- [x] chunkText 函数正确调用后端
- [x] buildFilter 函数正确调用后端
- [x] streamNLP 函数正确实现 SSE 处理
- [x] storeMemCube 函数正确调用后端
- [x] recallMemCube 函数正确调用后端
- [x] getMemCube 函数正确调用后端
- [x] deleteMemCube 函数正确调用后端
- [x] 旧的 chat/query 端点已移除
- [x] 旧的 memory/stream 端点已移除

## 前端 Hooks 检查

- [x] useNLP.ts 创建完成
- [x] useNLP.process() 方法正确
- [x] useNLP.query() 方法正确
- [x] useNLP.chunk() 方法正确
- [x] useNLP.stream() 方法正确
- [x] useMemCube.ts 创建完成
- [x] useMemCube.store() 方法正确
- [x] useMemCube.recall() 方法正确
- [x] useMemCube.get() 方法正确
- [x] useMemCube.remove() 方法正确
- [x] useStream.ts 创建完成
- [x] useStream.nlp() 事件处理正确

## 前端组件检查

- [x] NLPPanel.tsx 创建完成
- [x] NLPPanel 显示实体列表正确
- [x] NLPPanel 显示关系列表正确
- [x] NLPPanel 显示关键词列表正确
- [x] NLPPanel 显示时间信息正确
- [x] MemoryPanel.tsx 更新完成
- [x] MemoryPanel 显示 MemCube 类型正确
- [x] MemoryPanel 显示敏感度正确
- [x] App.tsx 集成新组件正确

## 管理端检查

- [x] frontend-admin API 更新完成
- [x] Dashboard 显示 NLP 引擎状态正确

## 集成测试检查

- [x] NLP 处理流程测试通过
- [x] MemCube 存储检索测试通过
- [x] SSE 流式处理测试通过
- [x] 端到端流程测试通过
