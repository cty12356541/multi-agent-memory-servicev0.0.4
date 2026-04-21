# NLP 引擎核心能力增强规范

## Why

当前 NLP 引擎基于 HanLP ELECTRA_SMALL 多任务模型，已实现基础 NER、分词、依存分析和关键词提取。但存在三个核心缺陷：（1）缺少指代消解，导致多轮对话中记忆碎片化；（2）关系抽取仅支持简单主谓宾，无法构建丰富知识图谱；（3）NLP 管线与 Embedding/向量检索完全割裂，结构化信息未反馈到检索质量。这三项直接制约记忆系统的召回质量和知识构建能力。

## What Changes

### hanlp_engine.py 增强
- **指代消解**：新增 `resolve_coreferences(text, context)` 方法，基于 NER + 依存分析 + 规则实现代词/零代词消解
- **关系类型扩展**：`extract_relations()` 从仅 nsubj/dobj 扩展到 10+ 种关系（因果/时序/归属/包含/修饰等）
- **NER 类型扩展**：`extract_entities()` 输出映射为统一类型（PERSON/LOCATION/ORGANIZATION/DATE/EVENT/PRODUCT/TECHNOLOGY/ROLE）
- **自定义实体词典**：新增 `add_custom_entities(word_list, entity_type)` 方法，注入 jieba 用户词典 + HanLP NER 后处理
- **置信度输出**：NER 和关系抽取结果附带置信度分数
- **批量处理接口**：新增 `batch_extract(texts)` 方法，支持一次推理处理多条文本

### query_processor.py 增强
- **查询扩展增强**：从 10 组硬编码同义词升级为基于 NER 实体 + 关键词的动态扩展
- **复杂时间推理**：支持 "最近N天"、"X之前/之后"、"每周" 等复合时间表达
- **查询意图分类**：新增 `classify_intent(query)` 方法，区分事实查询/关系查询/时间查询/列表查询

### post_processor.py 增强
- **语义去重**：基于 jieba 分词 + 编辑距离的近似去重，替代 hash 精确匹配
- **多因子重排序**：综合关键词匹配度 + 实体重叠度 + 时间近因性 + 长度因子排序
- **改进摘要**：抽取式摘要基于句子权重（位置 + 关键词密度）而非简单截断

### structured_memory_generator.py 增强
- **情感分析**：基于情感词典的简单情感分析，填充 MemCube 的 emotional 字段
- **NLP↔Embedding 联合**：将 NER 实体/关键词作为 metadata 传递给存储层，增强 Qdrant filtered search
- **增量 NLP 处理**：新增 `update_memcube(memcube, new_text)` 方法，支持对已有 MemCube 增量更新

### memcube.py 增强
- **自动分类**：新增 `classify_mem_type(text, entities, relations)` 工厂方法，基于规则自动判断记忆类型
- **敏感度评估**：基于实体类型 + 词典的自动敏感度评估

## Impact

### Affected Code
- `src/nlp/hanlp_engine.py` - 核心引擎增强
- `src/nlp/query_processor.py` - 查询处理增强
- `src/nlp/post_processor.py` - 后处理增强
- `src/nlp/structured_memory_generator.py` - 生成器增强
- `src/nlp/memcube.py` - 数据模型增强
- `src/nlp/multi_filter.py` - 过滤器无需变更（已支持多维）
- `src/memory_service/api/nlp_routes.py` - API 层需适配新接口（如批量处理）
- `src/memory_service/services/recall_service_v2.py` - 召回服务利用增强能力

## ADDED Requirements

### Requirement: 指代消解
系统 SHALL 提供指代消解能力，将文本中的代词（他/她/它/他们）和零代词解析为上下文中的具体实体。

#### Scenario: 代词消解
- **WHEN** 输入文本 "他负责服务器运维" 且上下文包含 "张三在上海工作"
- **THEN** 返回 [("他", "张三")]，将代词映射到具体实体

#### Scenario: 零代词消解
- **WHEN** 输入文本 "主要负责管理nginx和redis服务"（省略主语）且上下文包含 "张三"
- **THEN** 推断省略主语为 "张三"

### Requirement: 关系类型扩展
系统 SHALL 支持从依存分析中提取 10+ 种关系类型，包括但不限于：主谓(nsubj)、动宾(dobj)、定语(nmod)、状语(advmod)、因果、时序、归属、包含、修饰。

#### Scenario: 复杂关系抽取
- **WHEN** 输入 "张三的团队负责管理上海数据中心的服务器"
- **THEN** 返回包含归属("张三", "团队")、管理("团队", "服务器")、位于("服务器", "上海")等关系

### Requirement: 自定义实体词典
系统 SHALL 支持注入领域特定的实体词典，增强 NER 识别能力。

#### Scenario: 注入产品词典
- **WHEN** 调用 `add_custom_entities(["nginx", "redis", "kafka"], "PRODUCT")`
- **THEN** 后续 NER 识别中 "nginx" 被识别为 PRODUCT 类型实体

### Requirement: 查询意图分类
系统 SHALL 支持将用户查询分类为事实查询、关系查询、时间查询、列表查询等类型。

#### Scenario: 意图识别
- **WHEN** 输入 "张三上周参加了哪些会议？"
- **THEN** 返回意图为 "list_query"，关联实体 "张三"，关联时间 "上周"

### Requirement: 语义近似去重
系统 SHALL 支持基于文本相似度的去重，而非仅依赖精确 hash 匹配。

#### Scenario: 近似文本去重
- **WHEN** 召回结果包含 "张三在上海工作" 和 "张三在上海工作。"
- **THEN** 两条结果被识别为重复，仅保留一条

### Requirement: 多因子重排序
系统 SHALL 支持基于多因子（关键词匹配度 + 实体重叠度 + 时间近因性）的重排序。

#### Scenario: 智能重排序
- **WHEN** 查询 "服务器配置" 召回 10 条结果
- **THEN** 包含 "服务器" 和 "配置" 实体的结果排在前面，时间更新的结果优先

### Requirement: 情感分析
系统 SHALL 提供基于情感词典的简单情感分析，填充 MemCube 的 emotional 字段。

#### Scenario: 情感识别
- **WHEN** 输入 "服务器又挂了，太烦了"
- **THEN** MemCube.emotional = "frustrated"

### Requirement: 自动记忆分类
系统 SHALL 支持基于文本内容和 NLP 特征自动判断记忆类型。

#### Scenario: 事件识别
- **WHEN** 输入包含时间+人物+动作的文本 "2024年张三参加了AI大会"
- **THEN** 自动分类为 "event" 类型

### Requirement: 批量 NLP 处理
系统 SHALL 支持一次推理调用处理多条文本，减少模型加载开销。

#### Scenario: 批量处理
- **WHEN** 输入 10 条文本
- **THEN** 一次性完成所有文本的 NER/关系/关键词提取，性能优于逐条处理

## MODIFIED Requirements

### Requirement: NER 实体提取
原有 `extract_entities()` 仅返回 3 种类型。增强后返回统一映射的 8+ 种实体类型，并附带置信度分数。

#### Scenario: 增强实体提取
- **WHEN** 输入 "张三在北京大学参加了AI会议"
- **THEN** 返回 [("张三", "PERSON", 0.95), ("北京大学", "ORGANIZATION", 0.92), ("AI会议", "EVENT", 0.85)]

### Requirement: 关键词提取
原有 `extract_keywords()` 仅使用 jieba TF-IDF。增强后结合 HanLP 分词结果去停用词，提高关键词质量。

### Requirement: 查询扩展
原有 `rewrite_query()` 使用 10 组硬编码同义词。增强后基于 NER 实体 + HanLP 分词的动态扩展。

### Requirement: 摘要提取
原有 `extractive_summary()` 仅做截断。增强后基于句子权重（位置 + 关键词密度）选择关键句子。
