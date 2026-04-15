# HanLP驱动的LLM-Free记忆处理管道 Spec

## Why

当前记忆服务在录入和查询时过度依赖LLM进行语义分析、实体提取、关系抽取等处理，导致：

1. **成本高昂**：每次处理都需要调用LLM API，17-20秒延迟
2. **不必要调用**：80%的NLP任务（分词、词性标注、实体识别）可由经典NLP完成
3. **效率低下**：LLM是生成式模型（串行一个字一个字生成），而经典NLP是判别式模型（并行处理）

利用HanLP等高精度NLP库，处理速度可比LLM快40-1000倍，且精度足够满足记忆服务需求。

## What Changes

- **新增**：HanLP驱动的特征工程管道（Feature Engineering Pipeline）
- **新增**：语义分块引擎（Semantic Chunking Engine）
- **新增**：实体关系抽取器（Entity Relation Extractor）
- **新增**：结构化记忆生成器（Structured Memory Generator）
- **新增**：查询重写与路由引擎（Query Rewrite & Route Engine）
- **保留**：Embedding向量生成（Embedding模型）
- **保留**：Rerank重排
- 核心架构变化

```
输入文本 → 经典NLP处理管道 → 结构化记忆 → 向量存储
                ↑
        HanLP高精度NLP引擎
        (词性标注/实体识别/关系抽取/依存分析)

查询 → 经典NLP处理管道 → 查询重写 → 向量检索 → Rerank → 结果
              ↑
      HanLP特征提取
```

## Impact

- Affected code: `src/nlp/*`, `src/memory/*`, `src/storage/*`
- 影响记忆录入流程（Ingestion Pipeline）
- 影响记忆查询流程（Recall Pipeline）
- 影响记忆存储结构（MemCube结构）

***

## ADDED Requirements

### Requirement: HanLP特征工程管道

系统必须提供基于HanLP的高精度NLP处理能力，作为记忆管道的核心引擎。

#### Scenario: 实体识别（NER）

- **WHEN** 输入文本"张三昨天在上海签了合同"
- **THEN** HanLP应提取实体：\["张三", "上海"]
- **AND** 识别实体类型：PER（人）, LOC（地点）

#### Scenario: 词性标注（PoS）

- **WHEN** 输入文本"用户喜欢吃辣的食物"
- **THEN** HanLP应输出：\[(用户,n), (喜欢,v), (吃,v), (辣,a), (的,u), (食物,n)]

#### Scenario: 依存句法分析

- **WHEN** 输入文本"张三签了合同"
- **THEN** HanLP应输出主谓宾关系：SBV(张三-签), VOB(签-合同)

#### Scenario: 关系抽取

- **WHEN** 输入文本包含多实体
- **THEN** HanLP应抽取关系三元组：\[(张三, 签, 合同), (合同, 属于, 上海)]

### Requirement: 语义分块引擎

系统必须实现智能语义分块，避免固定长度分块导致的语义割裂。

#### 分块策略

- **优先级1**：段落边界（\n\n）
- **优先级2**：句子边界（。！？）
- **优先级3**：子句边界（，；）
- **优先级4**：强制截断（仅在极端情况下使用）

#### Chunk配置

- **chunk\_size**: 400-600字符（推荐500）
- **chunk\_overlap**: 50-100字符（推荐50）
- **semantic\_boundary\_weight**: 100分（段落）、90分（句子）、40-70分（子句）

#### Scenario: 语义完整分块

- **WHEN** 输入一段关于"服务器配置优化方案"的长文本
- **THEN** 系统应优先在句号处切分，保持"服务器配置"和"优化方案"不被切断
- **AND** 每个chunk应是有意义的知识单元

### Requirement: 结构化记忆生成器（MemCube）

系统必须将非结构化文本转换为MemCube标准化结构。

#### MemCube存储结构

```json
{
  "mem_id": "dx_2023_AMI",
  "type": "parameter|event|preference|knowledge",
  "access_policy": "string",
  "retention": "string",
  "sensitivity": "PII_L1|L2|L3",
  "content": {
    "original_text": "原始文本",
    "entities": ["实体1", "实体2"],
    "relations": ["实体1→关系→实体2"],
    "temporal": "2023-05-15",
    "emotional": "neutral|positive|negative|frustrated",
    "keywords": ["关键词1", "关键词2"],
    "summary": "核心摘要（可选）"
  }
}
```

#### Scenario: 文本结构化

- **WHEN** 输入"2023年Q4技术会议讨论了服务器配置优化方案"
- **THEN** 生成MemCube：
  ```json
  {
    "entities": ["2023年Q4", "技术会议", "服务器配置优化方案"],
    "relations": ["技术会议→讨论了→服务器配置优化方案"],
    "temporal": "2023-Q4",
    "keywords": ["技术会议", "服务器配置", "优化方案"]
  }
  ```

### Requirement: 查询重写与路由引擎

系统必须使用HanLP分析用户查询，实现精准路由。

#### 查询处理流程

1. **词性分析**：提取核心实体（名词）、动作（动词）、修饰语（形容词）
2. **时间识别**：提取时间词（昨天、上周、Q3）
3. **关系解析**：确定查询意图（who/what/when/where）
4. **查询扩展**：基于同义词和上下文补充查询
5. **多维过滤**：构建time\_range、entity\_type、relation\_type过滤器

#### Scenario: 查询重写

- **WHEN** 用户查询"怎么修复网络问题"
- **THEN** 系统应重写为"关于'网络延迟'的'CDN配置优化'和'路由表更新'解决方案"
- **AND** 提取时间范围（如果有）

#### Scenario: 精准过滤

- **WHEN** 用户查询"上周关于'服务器报错'的解决方案"
- **THEN** 系统应提取：
  - 核心实体：服务器报错
  - 时间限定：上周
  - 关系类型：解决方案
  - 执行分层检索，缩小80%检索范围

### Requirement: NLP后处理流水线

系统必须提供完整的NLP后处理流程。

#### 处理步骤

1. **清洗**：Regex去除噪声 → BeautifulSoup解析HTML
2. **去重**：向量相似度 > 0.85视为重复
3. **结构化**：jieba/HanLP提取实体，标记关键信息
4. **摘要**：TextRank抽取式摘要（不生成新文本）

#### Scenario: 召回片段处理

- **WHEN** 召回了5-10个文本片段
- **THEN** 系统应执行：去重 → 排序 → 抽取式摘要
- **AND** 输出格式化JSON（含高亮标签、元数据）

### Requirement: LLM调用触发条件

系统必须明确界定何时需要LLM介入。

#### LLM调用场景

- **深度推理**：需要理解因果关系、逻辑推断
- **生成式摘要**：需要将多段内容合并生成新摘要
- **意图理解模糊**：NLP无法准确理解用户意图
- **润色改写**：需要将技术文档改写为通俗易懂的语言

#### 非LLM调用场景（强制使用NLP）

- 基础分词和词性标注
- 实体识别和关系抽取
- 语义分块和结构化
- 查询重写和扩展
- 召回后处理（清洗、去重、抽取式摘要）

***

## MODIFIED Requirements

### Requirement: 记忆存储结构

原有的简单记忆存储结构需要扩展为MemCube结构。

#### 修改内容

- 新增 `entities` 字段：存储提取的实体列表
- 新增 `relations` 字段：存储关系三元组
- 新增 `keywords` 字段：存储关键词
- 新增 `temporal` 字段：存储时间信息
- 新增 `emotional` 字段：存储情感极性
- 保留 `content` 字段：存储原始文本

***

## REMOVED Requirements

### Requirement: LLM依赖的文本分析

**Reason**: 使用HanLP替代LLM进行词性分析、实体识别、关系抽取
**Migration**: 将现有的LLM分析调用替换为HanLP调用，仅在真正需要推理时保留LLM

***

## 技术选型理由

### 为什么选择HanLP而非jieba？

| 维度    | jieba          | HanLP                 |
| ----- | -------------- | --------------------- |
| 精度    | 中等（基于HMM）      | 极高（基于BiLSTM-CRF/BERT） |
| 速度    | 极快（0.01-0.05s） | 较快（0.1-0.5s）仍比LLM快40倍 |
| 依存分析  | 不支持            | 支持                    |
| 关系抽取  | 需自定义           | 内置支持                  |
| 自定义词典 | 支持             | 支持                    |

**决策**：对于记忆服务的实体识别和关系抽取需求，HanLP的精度优势远大于速度劣势。

### HanLP模型选择

| 模型             | 精度 | 速度 | 适用场景      |
| -------------- | -- | -- | --------- |
| HanLP-Lite     | 中等 | 极快 | 开发测试、简单场景 |
| BiLSTM-CRF     | 高  | 快  | 生产环境首选    |
| ELECTRA\_SMALL | 极高 | 中等 | 复杂语义分析    |
| BERT           | 最高 | 较慢 | 最高精度要求    |

**决策**：生产环境使用BiLSTM-CRF模型，平衡精度与速度。

***

## 性能指标

| 指标      | 当前（LLM） | 目标（HanLP） | 提升      |
| ------- | ------- | --------- | ------- |
| NLP处理延迟 | 17-20s  | 0.1-0.5s  | 40-200倍 |
| 实体识别准确率 | 90%+    | 95%+      | +5%     |
| 语义分块完整度 | 70%     | 95%       | +25%    |
| LLM调用次数 | 每请求     | 仅推理场景     | -80%    |

