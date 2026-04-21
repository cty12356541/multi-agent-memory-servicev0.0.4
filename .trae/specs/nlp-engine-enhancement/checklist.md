# NLP 引擎核心能力增强检查清单

## hanlp_engine.py 核心增强检查

- [x] 指代消解: `resolve_coreferences(text, context_entities)` 方法存在且正确处理代词（他/她/它/他们/其）
- [x] 指代消解: 零代词消解能识别无主语句并从上下文继承主语
- [x] 关系扩展: `extract_relations()` 返回 10+ 种关系类型（不仅是 nsubj/dobj）
- [x] 关系映射: 依存标签正确映射为语义关系标签（belongs_to, manages, located_at 等）
- [x] NER 类型: `extract_entities()` 返回 8+ 种统一类型（PERSON/LOCATION/ORGANIZATION/DATE/EVENT/PRODUCT/TECHNOLOGY/ROLE）
- [x] NER 置信度: 每个实体附带置信度分数
- [x] 自定义词典: `add_custom_entities(word_list, entity_type)` 方法存在且注入后 NER 能识别自定义实体
- [x] 批量处理: `batch_extract(texts)` 方法存在且正确处理多条文本

## query_processor.py 查询处理增强检查

- [x] 意图分类: `classify_intent(query)` 方法存在且能区分 fact/relation/time/list 查询
- [x] 动态扩展: 查询扩展基于 NER 实体 + 动词同义词，不仅依赖硬编码表
- [x] 复杂时间: 支持 "最近N天"、"X之前/之后"、"每周"、"从X到Y" 等复合时间表达
- [x] 时间返回: 时间范围返回具体的 start/end 日期字符串

## post_processor.py 后处理增强检查

- [x] 语义去重: 基于 Jaccard 相似度去重，相似度阈值可配置
- [x] 语义去重: 保留信息量更大的结果
- [x] 多因子排序: 综合关键词匹配度 + 实体重叠度 + 时间近因性
- [x] 多因子排序: 权重可配置
- [x] 抽取式摘要: 基于句子权重选择（非简单截断）
- [x] 抽取式摘要: 首句有位置权重加成

## memcube.py 数据模型增强检查

- [x] 自动分类: `classify_mem_type()` 能正确识别 event/preference/parameter/knowledge
- [x] 敏感度评估: `assess_sensitivity()` 能识别 PII_L1（身份证/手机号）/ PII_L2（人名+地点）/ PII_L3
- [x] 自动分类集成到 `create_memcube()` 工厂方法

## structured_memory_generator.py 生成器增强检查

- [x] 情感分析: MemCube 的 emotional 字段被正确填充（不再是固定 "neutral"）
- [x] 情感分析: 正面/负面/沮丧情绪能被正确识别
- [x] NLP metadata: MemCube 携带 nlp_metadata 字段（entities/entity_types/keywords/intent）
- [x] 增量处理: `update_memcube(memcube, new_text)` 能合并新实体/关键词/时间

## 集成测试检查

- [x] 指代消解测试通过（代词场景 + 零代词场景）
- [x] 关系类型扩展测试通过（10+ 种关系）
- [x] 查询意图分类测试通过
- [x] 语义去重测试通过
- [x] 多因子重排序测试通过
- [x] 情感分析测试通过
- [x] 自动分类 + 敏感度评估测试通过
- [x] 下游模块兼容性验证通过（StructuredMemoryGenerator / QueryProcessor / nlp_routes）
