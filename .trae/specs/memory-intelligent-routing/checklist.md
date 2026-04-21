# Checklist

## 特性1: 长文本分层分析与对话优化
- [ ] SemanticChunker 分块后每个 chunk 记录 parent_doc_id 和 chunk_index
- [ ] 长文本输入自动生成文档级摘要并存入 Redis 短期记忆
- [ ] 每个 chunk 生成独立摘要
- [ ] 多轮对话格式（"用户:/助手:" 交替）能被自动识别
- [ ] 对话按轮次拆分后独立分析，保留轮次间上下文关系
- [ ] 从文档摘要可追溯到具体 chunk

## 特性2: 写入时自动智能路由
- [ ] WriteRouter 能根据 classify_mem_type 结果决定存储目标
- [ ] 结构化事实（高置信度主谓宾）自动写入 PG-Fact Store
- [ ] 语义内容自动生成 embedding 并写入 Qdrant Vector Store
- [ ] NLP 提取的实体关系自动写入 Neo4j Graph Store
- [ ] 所有数据仍保留原始日志写入 PG-Mid Log Store
- [ ] 同一条数据可同时写入多个存储后端
- [ ] 写入API向后兼容 — 无NLP结果时仍走原有路径
- [ ] 每次写入的路由决策被记录在日志中

## 集成验证
- [ ] 长文本 "张三在华为工作..." 写入后，能从 PG-Fact 查到 (张三, 工作于, 华为)
- [ ] 同一文本写入后，能从 Neo4j 查到张三和华为的关系
- [ ] 同一文本写入后，能从 Qdrant 通过语义搜索找到
- [ ] 多轮对话写入后，能召回完整的对话历史和上下文演进
