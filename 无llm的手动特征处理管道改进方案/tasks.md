# Tasks - HanLP驱动的LLM-Free记忆处理管道

## 任务清单

### 阶段一：HanLP基础能力建设（P0）

- [ ] Task 1.1: 创建HanLP NLP模块结构
  - [ ] SubTask 1.1.1: 创建 `src/nlp/__init__.py` 模块初始化
  - [ ] SubTask 1.1.2: 创建 `src/nlp/hanlp_engine.py` HanLP引擎封装
  - [ ] SubTask 1.1.3: 配置HanLP BiLSTM-CRF模型（生产环境）
  - [ ] SubTask 1.1.4: 实现模型预加载和单例模式
  - [ ] SubTask 1.1.5: **验证**：HanLP不调用任何LLM API

- [ ] Task 1.2: 实现核心NLP能力（仅用HanLP）
  - [ ] SubTask 1.2.1: 实现 `tokenize()` 分词和词性标注（HanLP `seg()`）
  - [ ] SubTask 1.2.2: 实现 `extract_entities()` 命名实体识别（HanLP `ner()`）
  - [ ] SubTask 1.2.3: 实现 `parse_dependencies()` 依存句法分析（HanLP `dep()`）
  - [ ] SubTask 1.2.4: 实现 `extract_relations()` 关系抽取（HanLP `rel()`）
  - [ ] SubTask 1.2.5: 实现 `extract_keywords()` 关键词提取（HanLP TextRank）
  - [ ] SubTask 1.2.6: 编写单元测试验证所有NLP能力

### 阶段二：语义分块引擎（P0）

- [ ] Task 2.1: 实现语义分块器（基于HanLP）
  - [ ] SubTask 2.1.1: 创建 `src/nlp/semantic_chunker.py`
  - [ ] SubTask 2.1.2: 实现优先级分隔符策略（段落>句子>子句）
  - [ ] SubTask 2.1.3: 实现断点评分机制（100分段落、90分句子、40-70分子句）
  - [ ] SubTask 2.1.4: 实现动态搜索窗口（400-500字符范围）
  - [ ] SubTask 2.1.5: 实现递归分块（对超长段落使用下一级分隔符）
  - [ ] SubTask 2.1.6: 使用HanLP `seg()` 识别句子边界
  - [ ] SubTask 2.1.7: 编写单元测试验证分块完整性

- [ ] Task 2.2: 配置分块参数
  - [ ] SubTask 2.2.1: 定义 chunk_size 默认值（500字符）
  - [ ] SubTask 2.2.2: 定义 chunk_overlap 默认值（50字符）
  - [ ] SubTask 2.2.3: 实现参数可配置化

### 阶段三：MemCube结构化记忆生成器（P0）

- [ ] Task 3.1: 实现MemCube数据模型
  - [ ] SubTask 3.1.1: 创建 `src/nlp/memcube.py`
  - [ ] SubTask 3.1.2: 定义MemCubeSchema数据类
  - [ ] SubTask 3.1.3: 实现实体提取到entities字段（HanLP NER）
  - [ ] SubTask 3.1.4: 实现实体类型到entity_types字段
  - [ ] SubTask 3.1.5: 实现关系抽取到relations字段（HanLP关系抽取）
  - [ ] SubTask 3.1.6: 实现关键词提取到keywords字段（HanLP TextRank）
  - [ ] SubTask 3.1.7: 实现时间识别到temporal字段
  - [ ] SubTask 3.1.8: 编写单元测试验证结构化输出

- [ ] Task 3.2: 实现结构化生成管道
  - [ ] SubTask 3.2.1: 创建 `src/nlp/structured_memory_generator.py`
  - [ ] SubTask 3.2.2: 实现文本→MemCube的完整转换流程
  - [ ] SubTask 3.2.3: 集成语义分块器
  - [ ] SubTask 3.2.4: **验证**：整个管道仅使用HanLP，不调用LLM API

### 阶段四：查询重写与路由引擎（P0）

- [ ] Task 4.1: 实现查询处理器（仅用HanLP）
  - [ ] SubTask 4.1.1: 创建 `src/nlp/query_processor.py`
  - [ ] SubTask 4.1.2: 实现 `extract_core_entities()` 核心实体提取（HanLP NER）
  - [ ] SubTask 4.1.3: 实现 `extract_time_range()` 时间范围识别（HanLP词性）
  - [ ] SubTask 4.1.4: 实现 `extract_relation_type()` 关系类型识别（HanLP依存）
  - [ ] SubTask 4.1.5: 实现 `rewrite_query()` 查询重写（规则库+同义词词表，非LLM）
  - [ ] SubTask 4.1.6: 编写单元测试验证查询处理

- [ ] Task 4.2: 实现多维过滤器
  - [ ] SubTask 4.2.1: 创建 `src/nlp/multi_filter.py`
  - [ ] SubTask 4.2.2: 实现基于实体的过滤
  - [ ] SubTask 4.2.3: 实现基于时间范围的过滤
  - [ ] SubTask 4.2.4: 实现基于关系类型的过滤
  - [ ] SubTask 4.2.5: 编写单元测试验证过滤效果

### 阶段五：NLP后处理流水线（P1）

- [ ] Task 5.1: 实现召回后处理器（仅用HanLP）
  - [ ] SubTask 5.1.1: 创建 `src/nlp/post_processor.py`
  - [ ] SubTask 5.1.2: 实现 `clean_text()` 文本清洗（Regex去噪）
  - [ ] SubTask 5.1.3: 实现 `deduplicate()` 语义去重（HanLP相似度）
  - [ ] SubTask 5.1.4: 实现 `rerank()` 按重要性排序
  - [ ] SubTask 5.1.5: 实现 `extractive_summary()` 抽取式摘要（HanLP TextRank，无生成）
  - [ ] SubTask 5.1.6: 编写集成测试验证后处理效果

- [ ] Task 5.2: 实现格式化输出
  - [ ] SubTask 5.2.1: 实现关键信息高亮标记
  - [ ] SubTask 5.2.2: 实现JSON格式输出
  - [ ] SubTask 5.2.3: 实现元数据附加

### 阶段六：外部服务集成（P1）

- [ ] Task 6.1: 集成Embedding服务
  - [ ] SubTask 6.1.1: 创建 `src/services/embedding_client.py`
  - [ ] SubTask 6.1.2: 实现批量嵌入接口
  - [ ] SubTask 6.1.3: 实现嵌入结果缓存（基于内容哈希）
  - [ ] SubTask 6.1.4: 编写单元测试验证集成

- [ ] Task 6.2: 集成Rerank服务
  - [ ] SubTask 6.2.1: 创建 `src/services/rerank_client.py`
  - [ ] SubTask 6.2.2: 实现重排接口
  - [ ] SubTask 6.2.3: 实现分数阈值过滤
  - [ ] SubTask 6.2.4: 编写单元测试验证集成

### 阶段六点五：存储层协作与Neo4j集成（P1）

- [ ] Task 6.3: 实现Redis (L1) 短期记忆协作
  - [ ] SubTask 6.3.1: 创建 `src/storage/redis_summary_store.py`
  - [ ] SubTask 6.3.2: 实现HanLP摘要生成 → Redis写入流程
  - [ ] SubTask 6.3.3: 实现关键词Tags提取和存储
  - [ ] SubTask 6.3.4: 编写单元测试验证Redis协作

- [ ] Task 6.4: 实现PostgreSQL (L2) 事件日志协作
  - [ ] SubTask 6.4.1: 创建 `src/storage/postgres_memory_store.py`
  - [ ] SubTask 6.4.2: 实现HanLP NER → JSONB字段映射
  - [ ] SubTask 6.4.3: 实现memory_logs表写入逻辑
  - [ ] SubTask 6.4.4: 编写单元测试验证PostgreSQL L2协作

- [ ] Task 6.5: 实现PostgreSQL (L3) 关系事实协作
  - [ ] SubTask 6.5.1: 创建 `src/storage/postgres_facts_store.py`
  - [ ] SubTask 6.5.2: 实现HanLP依存分析 → 三元组抽取
  - [ ] SubTask 6.5.3: 实现facts表写入逻辑
  - [ ] SubTask 6.5.4: 编写单元测试验证PostgreSQL L3协作

- [ ] Task 6.6: 实现Qdrant (L3) 向量记忆协作
  - [ ] SubTask 6.6.1: 创建 `src/storage/qdrant_vector_store.py`
  - [ ] SubTask 6.6.2: 实现HanLP语义分块 → Qdrant写入
  - [ ] SubTask 6.6.3: 实现Payload元数据（keywords/entities）填充
  - [ ] SubTask 6.6.4: 实现混合检索（关键词过滤+向量相似度）
  - [ ] SubTask 6.6.5: 编写单元测试验证Qdrant协作

- [ ] Task 6.7: 实现Neo4j (可选) 知识图谱协作
  - [ ] SubTask 6.7.1: 创建 `src/storage/neo4j_graph_store.py`
  - [ ] SubTask 6.7.2: 实现路径一：基于句法分析的SPO抽取
  - [ ] SubTask 6.7.3: 实现路径二：基于NER与关系抽取
  - [ ] SubTask 6.7.4: 实现路径三：基于模板的批量构建
  - [ ] SubTask 6.7.5: 编写单元测试验证Neo4j协作

### 阶段六点六：自动建表与Schema推断（P1）

- [ ] Task 6.8: 实现自动建表与Schema推断
  - [ ] SubTask 6.8.1: 创建 `src/nlp/auto_schema_generator.py`
  - [ ] SubTask 6.8.2: 实现HanLP批量NER分析器
  - [ ] SubTask 6.8.3: 实现词性→SQL类型映射规则（POS_TO_SQL_TYPE）
  - [ ] SubTask 6.8.4: 实现字段频率统计（必填/可选判定）
  - [ ] SubTask 6.8.5: 实现DDL语句生成器
  - [ ] SubTask 6.8.6: 实现TableCreationListener监听器
  - [ ] SubTask 6.8.7: 实现SQLAlchemy DDL执行接口
  - [ ] SubTask 6.8.8: 编写单元测试验证自动建表

- [ ] Task 6.9: 实现Schema版本管理与迁移
  - [ ] SubTask 6.9.1: 创建 `src/storage/schema_version_store.py`
  - [ ] SubTask 6.9.2: 实现Schema注册表（记录已创建的表结构）
  - [ ] SubTask 6.9.3: 实现Schema变更检测（新实体出现时触发重建）
  - [ ] SubTask 6.9.4: 编写单元测试验证Schema管理

### 阶段七：记忆管道集成（P1）

- [ ] Task 7.1: 集成NLP引擎到记忆录入流程
  - [ ] SubTask 7.1.1: 修改记忆存储服务集成HanLP
  - [ ] SubTask 7.1.2: 实现NLP预处理→语义分块→MemCube生成的完整流程
  - [ ] SubTask 7.1.3: 更新向量存储Payload结构
  - [ ] SubTask 7.1.4: **验证**：录入流程仅用HanLP（无LLM调用）
  - [ ] SubTask 7.1.5: 编写集成测试验证录入流程

- [ ] Task 7.2: 集成NLP引擎到记忆查询流程
  - [ ] SubTask 7.2.1: 修改查询服务集成查询处理器
  - [ ] SubTask 7.2.2: 实现NLP查询重写→多维过滤→向量检索流程
  - [ ] SubTask 7.2.3: 集成NLP后处理器
  - [ ] SubTask 7.2.4: **验证**：查询流程仅调用Embedding和Rerank服务（无LLM调用）
  - [ ] SubTask 7.2.5: 编写集成测试验证查询流程

### 阶段八：LLM调用代码移除（P0）

- [ ] Task 8.1: 移除所有LLM API调用
  - [ ] SubTask 8.1.1: 审计代码库找出所有LLM调用点
  - [ ] SubTask 8.1.2: 替换为HanLP实现
  - [ ] SubTask 8.1.3: 移除jieba/THULAC等其他NLP库引用（仅保留HanLP）
  - [ ] SubTask 8.1.4: 移除LLM配置相关代码
  - [ ] SubTask 8.1.5: 更新环境变量和配置
  - [ ] SubTask 8.1.6: **验证**：代码库中无任何LLM API调用

### 阶段九：性能优化与监控（P2）

- [ ] Task 9.1: 模型预加载与缓存
  - [ ] SubTask 9.1.1: 实现HanLP模型应用启动时预加载
  - [ ] SubTask 9.1.2: 实现NLP结果缓存（基于内容哈希）
  - [ ] SubTask 9.1.3: 配置模型并行加载

- [ ] Task 9.2: 性能监控
  - [ ] SubTask 9.2.1: 添加NLP处理延迟监控
  - [ ] SubTask 9.2.2: 添加实体识别准确率监控
  - [ ] SubTask 9.2.3: 添加LLM调用次数统计（应始终为0）

---

## 任务依赖关系

```
Task 1.1 (HanLP模块结构) → Task 1.2 (核心NLP能力)
Task 1.2 → Task 2.1 (语义分块) 和 Task 3.1 (MemCube模型) 和 Task 4.1 (查询处理)
Task 2.1 → Task 3.2 (结构化生成器，依赖分块)
Task 3.1 + Task 3.2 → Task 7.1 (录入流程集成)
Task 4.1 + Task 4.2 → Task 7.2 (查询流程集成)
Task 5.1 + Task 5.2 → Task 7.2 (后处理集成)
Task 6.1 + Task 6.2 → Task 7.1 + Task 7.2 (外部服务集成)
Task 7.1 + Task 7.2 → Task 8.1 (LLM代码移除)
Task 8.1 → Task 9.x (性能优化)
```

## 并行执行建议

可并行执行的任务组：
- **Group 1**: Task 1.1, Task 2.1, Task 3.1, Task 4.1（基础组件可并行开发）
- **Group 2**: Task 1.2, Task 4.2（核心能力可并行）
- **Group 3**: Task 3.2, Task 5.1, Task 5.2（生成器和后处理可并行）
- **Group 4**: Task 6.1, Task 6.2（外部服务集成可并行）
- **Group 5**: Task 7.1, Task 7.2（集成测试可并行，依赖Group 1-4）
- **Group 6**: Task 8.1（LLM代码移除，依赖所有实现任务）
- **Group 7**: Task 9.1, Task 9.2（性能优化任务可并行）
