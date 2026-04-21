# Tasks

## Task 1: hanlp_engine.py 核心增强
- [x] 1.1 新增指代消解模块 `resolve_coreferences(text, context_entities)`
  - 基于依存分析识别代词（他/她/它/他们/其）
  - 结合上下文 NER 实体进行代词-实体匹配（性别/数量一致性规则）
  - 零代词消解：识别无主语句，从上下文继承主语
- [x] 1.2 扩展关系抽取类型
  - 从 nsubj/dobj 扩展到: nsubj(主谓), dobj(动宾), nmod(定语), advmod(状语), nummod(数量), amod(形容词修饰), case(介词), conj(并列), compound(复合)
  - 映射为语义关系标签: belongs_to, manages, located_at, modifies, causes, temporal
- [x] 1.3 NER 类型映射与置信度
  - 将 HanLP 原始 NER 标签映射为统一类型: PERSON, LOCATION, ORGANIZATION, DATE, EVENT, PRODUCT, TECHNOLOGY, ROLE
  - 为每个实体附加置信度分数（基于依存分析一致性 + 实体长度启发式）
- [x] 1.4 自定义实体词典支持
  - `add_custom_entities(word_list, entity_type)` 方法
  - 注入 jieba 用户词典 + NER 后处理匹配
- [x] 1.5 批量处理接口
  - `batch_extract(texts)` 方法，复用模型实例一次处理多条文本
  - 返回 `list[dict]`，每个 dict 包含 entities/relations/keywords

## Task 2: query_processor.py 查询处理增强
- [x] 2.1 查询意图分类器 `classify_intent(query)`
  - 规则分类: fact_query(实体+关系词), relation_query(实体+实体), time_query(时间词), list_query(哪些/列表/所有)
  - 返回 `{"intent": "fact_query", "confidence": 0.9}`
- [x] 2.2 动态查询扩展
  - 基于 NER 实体类型扩展（PER→人名, LOC→地点）
  - 基于动词同义词扩展（保留原硬编码表 + 新增通用动词表）
  - 扩展上限控制（最多 8 个扩展词）
- [x] 2.3 复杂时间推理
  - 新增模式: "最近N天/周/月", "X之前/之后", "每周/每月", "N天内", 具体日期范围 "从X到Y"
  - 返回 `{"type": "range", "start": "2024-03-01", "end": "2024-03-15"}`

## Task 3: post_processor.py 后处理增强
- [x] 3.1 语义近似去重
  - 基于 jieba 分词 + Jaccard 相似度的近似去重
  - 相似度阈值可配置（默认 0.85）
  - 保留信息量更大的结果（实体/关键词更多）
- [x] 3.2 多因子重排序
  - 因子1: 关键词匹配度（查询关键词在结果中的命中比例）
  - 因子2: 实体重叠度（查询实体与结果实体的交集比例）
  - 因子3: 时间近因性（越新分数越高，指数衰减）
  - 加权求和，权重可配置
- [x] 3.3 改进抽取式摘要
  - 将文本按句子切分
  - 每句计算权重 = 位置权重(首句加成) + 关键词密度
  - 选择权重最高的 N 句作为摘要（N 由 max_len 决定）

## Task 4: memcube.py 数据模型增强
- [x] 4.1 自动记忆分类 `classify_mem_type(text, entities, relations)`
  - event: 包含时间+人物+动作
  - preference: 包含偏好词（喜欢/偏好/推荐/讨厌）
  - parameter: 包含配置词（设置/参数/配置/阈值）
  - knowledge: 默认类型
- [x] 4.2 自动敏感度评估 `assess_sensitivity(text, entities)`
  - PII_L1: 包含身份证/手机号/银行卡等（正则匹配）
  - PII_L2: 包含人名+地点组合、组织名
  - PII_L3: 默认

## Task 5: structured_memory_generator.py 生成器增强
- [x] 5.1 情感分析集成
  - 内置中文情感词典（正面词 + 负面词各 ~50 词 + 挫折词 ~14 词）
  - 计算情感得分，映射到 MemCube.emotional
  - 阈值: score > 0.3 → positive, score < -0.3 → negative, frustrated 优先匹配
- [x] 5.2 NLP↔Embedding 联合 metadata
  - `generate()` 返回的 MemCube 携带 `nlp_metadata` 字段
  - 包含: entities(列表), entity_types(映射), keywords(列表)
  - 供存储层传递给 Qdrant 的 payload 进行 filtered search
- [x] 5.3 增量 NLP 处理 `update_memcube(memcube, new_text)`
  - 合并新文本的 NER 实体到已有 MemCube（去重）
  - 合并新关键词
  - 更新时间信息（如果新文本包含更新的时间）

## Task 6: 集成测试与验证
- [x] 6.1 编写 NLP 引擎增强测试
  - 指代消解测试（代词 + 零代词场景）
  - 关系类型扩展测试（10+ 种关系）
  - 查询意图分类测试
  - 语义去重测试
  - 多因子重排序测试
  - 情感分析测试
  - 自动分类 + 敏感度评估测试
- [x] 6.2 验证下游模块兼容性
  - StructuredMemoryGenerator 使用增强后的引擎正常工作
  - QueryProcessor 使用增强后的引擎正常工作
  - nlp_routes API 返回格式兼容（3 元组/4 元组适配完成）

# Task Dependencies
- Task 2, Task 4, Task 5 依赖 Task 1（需要增强后的 hanlp_engine）
- Task 3 独立（post_processor 不依赖其他增强）
- Task 6 依赖 Task 1-5 全部完成
