# Checklist - HanLP驱动的LLM-Free记忆处理管道

## 阶段一：HanLP基础能力建设

- [ ] HanLP引擎正确加载BiLSTM-CRF模型
- [ ] tokenize()返回正确的分词和词性标注结果（HanLP seg()）
- [ ] extract_entities()能识别人名、地名、机构名等实体（HanLP ner()）
- [ ] parse_dependencies()返回正确的依存关系（HanLP dep()）
- [ ] extract_relations()能抽取关系三元组（HanLP rel()）
- [ ] extract_keywords()能提取关键词列表（HanLP TextRank）
- [ ] HanLP模型在应用启动时预加载
- [ ] **验证**：HanLP不调用任何LLM API
- [ ] NLP能力单元测试覆盖率达到100%

## 阶段二：语义分块引擎

- [ ] 语义分块器正确识别段落边界（\n\n）
- [ ] 语义分块器正确识别句子边界（。！？）
- [ ] 语义分块器正确识别子句边界（，；）
- [ ] 分块大小控制在500字符附近（±20%）
- [ ] 重叠量控制在50字符附近（±20%）
- [ ] 递归分块正确处理超长段落
- [ ] 分块语义完整性验证通过（无句子割裂）
- [ ] **使用HanLP seg()识别句子边界**（不使用jieba等其他库）
- [ ] 语义分块单元测试验证通过

## 阶段三：MemCube结构化记忆生成器

- [ ] MemCubeSchema数据类正确定义
- [ ] entities字段正确提取实体列表（HanLP NER）
- [ ] entity_types字段正确存储实体类型（PER/LOC/TIME/EVENT等）
- [ ] relations字段正确存储关系三元组（HanLP关系抽取）
- [ ] keywords字段正确存储关键词（HanLP TextRank）
- [ ] temporal字段正确识别时间信息
- [ ] emotional字段正确识别情感极性
- [ ] 原始文本正确保留在original_text字段
- [ ] 结构化生成器集成语义分块器
- [ ] **验证**：整个管道仅使用HanLP，不调用LLM API
- [ ] MemCube生成集成测试通过

## 阶段四：查询重写与路由引擎

- [ ] extract_core_entities()正确提取名词短语（HanLP NER）
- [ ] extract_time_range()正确识别时间词（HanLP词性）
- [ ] extract_relation_type()正确识别关系类型（HanLP依存）
- [ ] rewrite_query()使用规则库+同义词词表扩展（**非LLM**）
- [ ] 多维过滤器能按实体过滤
- [ ] 多维过滤器能按时间范围过滤
- [ ] 多维过滤器能按关系类型过滤
- [ ] 查询处理单元测试通过

## 阶段五：NLP后处理流水线

- [ ] clean_text()能去除HTML标签和噪声（Regex）
- [ ] deduplicate()能识别相似度>0.85的重复片段（HanLP相似度）
- [ ] rerank()能按重要性排序片段
- [ ] extractive_summary()使用HanLP TextRank抽取式摘要（**无生成**）
- [ ] 关键信息高亮标记正确实现
- [ ] JSON格式输出正确
- [ ] 后处理流水线集成测试通过

## 阶段六：外部服务集成

- [ ] Embedding客户端正确集成已部署服务
- [ ] 批量嵌入接口正常工作
- [ ] 嵌入结果缓存（基于内容哈希）正常工作
- [ ] Rerank客户端正确集成已部署服务
- [ ] 重排接口正常工作
- [ ] 分数阈值过滤正常工作
- [ ] 外部服务集成单元测试通过

## 阶段六点五：存储层协作与Neo4j集成

- [ ] Redis (L1) 协作：HanLP摘要正确写入Redis
- [ ] Redis (L1) 协作：Keywords/Tags正确提取和存储
- [ ] PostgreSQL (L2) 协作：HanLP NER结果正确映射到JSONB
- [ ] PostgreSQL (L2) 协作：memory_logs表写入正常
- [ ] PostgreSQL (L3) 协作：HanLP依存分析正确生成三元组
- [ ] PostgreSQL (L3) 协作：facts表写入正常
- [ ] Qdrant (L3) 协作：HanLP语义分块正确执行
- [ ] Qdrant (L3) 协作：Payload元数据（keywords/entities）正确填充
- [ ] Qdrant (L3) 协作：混合检索（关键词过滤+向量相似度）正常
- [ ] Neo4j (可选) 协作：路径一SPO抽取正常
- [ ] Neo4j (可选) 协作：路径二NER+关系抽取正常
- [ ] Neo4j (可选) 协作：路径三模板批量构建正常
- [ ] 存储层协作单元测试全部通过

## 阶段七：记忆管道集成

- [ ] 记忆录入流程集成NLP管道
- [ ] 文本→HanLP NLP→语义分块→MemCube→Embedding→向量存储流程打通
- [ ] 向量存储Payload正确包含entities、keywords等字段
- [ ] 记忆查询流程集成NLP管道
- [ ] 查询→HanLP NLP→查询重写→多维过滤→Embedding→向量检索→Rerank流程打通
- [ ] 召回后处理正确执行
- [ ] 录入流程集成测试通过
- [ ] 查询流程集成测试通过

## 阶段八：LLM调用代码移除

- [ ] 代码库审计完成，找出所有LLM调用点
- [ ] 所有LLM调用已替换为HanLP实现
- [ ] **已移除jieba/THULAC等其他NLP库引用**（仅保留HanLP）
- [ ] LLM配置相关代码已移除
- [ ] 环境变量和配置已更新（移除LLM相关配置）
- [ ] **验证**：代码库中无任何LLM API调用
- [ ] **验证**：所有NLP功能由HanLP实现（唯一NLP引擎）

## 阶段九：性能优化与监控

- [ ] HanLP模型启动时预加载完成
- [ ] NLP结果缓存命中率达到预期
- [ ] NLP处理延迟<500ms（1000字文本）
- [ ] NLP处理延迟监控指标正确采集
- [ ] 实体识别准确率监控指标正确采集
- [ ] LLM调用次数统计为0

## 最终验收

- [ ] **关键约束**：HanLP是**唯一的语义分析组件**
- [ ] **关键约束**：整个记忆管道完全脱离LLM API依赖
- [ ] **允许**：Embedding服务调用（已部署）
- [ ] **允许**：Rerank服务调用（已部署）
- [ ] **关键约束**：HanLP是数据流转中枢，协作Redis/PostgreSQL/Qdrant/Neo4j四个存储层
- [ ] HanLP BiLSTM-CRF精度达到95%以上
- [ ] NLP处理速度比原LLM方案快40倍以上
- [ ] 语义分块完整度达到95%以上
- [ ] 所有单元测试通过
- [ ] 所有集成测试通过
