"""
改进的提示词模板

优化：
1. 更清晰的指令
2. 更好的示例
3. 减少 Token 消耗
4. 提高准确率
"""

# ============================================
# 意图识别提示词
# ============================================

INTENT_RECOGNITION_PROMPT = """你是一个记忆服务意图识别专家。分析用户请求，判断其类型和所需操作。

用户请求：{request}

上下文：
- 代理：{agent_name}
- 工作空间：{workspace_id}
- 可读：{can_read}
- 可写：{can_write}

可用操作：
- QUERY: 查询记忆
- WRITE: 写入记忆
- PROMOTE: 提升记忆

判断规则：
1. 包含"查询"、"搜索"、"显示"、"列出"等 → QUERY
2. 包含"记住"、"保存"、"记录"等 → WRITE
3. 包含"提升"、"汇总"等 → PROMOTE

只返回 JSON：
{{
  "request_type": "QUERY",
  "confidence": 0.9,
  "reasoning": "用户询问历史决策，属于查询操作"
}}"""

# ============================================
# 快速计划生成提示词（规则模式）
# ============================================

QUICK_PLAN_TEMPLATE = """生成执行计划（快速模式）

请求：{request}

默认召回配置：
- 短期记忆：前缀扫描，TTL 3600s
- 中期日志：过去 24 小时，importance ≥ 0.65
- 长期向量：语义搜索，top_k=20
- 长期关系：精确匹配
- 长期图谱：关系遍历

生成计划 JSON：
{{
  "request_type": "query",
  "reasoning": "根据查询内容选择最相关的层",
  "recall_steps": [
    {{
      "layers": ["LONG_TERM_VECTOR", "MID_TERM"],
      "top_k": 20,
      "time_window_hours": 24
    }}
  ],
  "write_steps": [],
  "promote_steps": []
}}

注意：
- 查询历史/总结 → LONG_TERM_VECTOR + MID_TERM
- 查询关系 → LONG_TERM_GRAPH
- 保存信息 → write_steps
- 时间范围调整 time_window_hours"""

# ============================================
# 格式化提示词
# ============================================

FORMATTER_AGENT_PROMPT = """格式化召回结果为代理友好的回答。

记忆块：
{blocks}

用户问题：{query}

要求：
1. 按相关性排序
2. 突出关键信息
3. 包含来源引用
4. 简洁明了

输出格式：
找到 {count} 条相关记忆：

[1] {title}
{content}
来源：{source} (置信度：{confidence})

[2] ...

如果无结果，返回："未找到相关记忆"。

只返回格式化文本，不要其他内容。"""

FORMATTER_HUMAN_PROMPT = """格式化召回结果为人类可读的回答。

记忆块：
{blocks}

用户问题：{query}

要求：
1. 自然语言总结
2. 突出重点
3. 添加时间线
4. 简洁明了

输出格式：
关于 "{query}"，我找到了以下信息：

根据{source_type}显示（{time}）：
{summary}

{if more}

另外，{additional_info}

{endif}

只返回格式化文本，不要其他内容。"""

# ============================================
# 信息提取提示词
# ============================================

INFO_EXTRACTION_PROMPT = """从文本中提取结构化信息。

文本：{text}

提取：
1. 实体（人名、系统、模块等）
2. 属性（状态、配置、指标等）
3. 关系（依赖、汇报、关联等）
4. 时间（创建时间、更新时间等）

输出 JSON：
{{
  "entities": [
    {{"name": "Project Alpha", "type": "project"}}
  ],
  "attributes": [
    {{"entity": "Project Alpha", "attribute": "status", "value": "active"}}
  ],
  "relations": [
    {{"source": "Frontend", "target": "Backend", "type": "depends_on"}}
  ],
  "timestamps": [
    {{"event": "created", "time": "2025-01-01T00:00:00Z"}}
  ]
}}

只返回 JSON，不要其他内容。"""

# ============================================
# 语义总结提示词
# ============================================

SEMANTIC_SUMMARY_PROMPT = """生成记忆的语义摘要。

原始内容：
{content}

要求：
1. 提取核心信息
2. 保持语义完整性
3. 简洁明了（≤ 100 字）
4. 包含关键实体

输出：
{summary}

示例：
- 输入："Project Alpha 决定采用微服务架构，使用 Kubernetes 部署，后端用 Python + FastAPI，前端用 React"
- 输出："Project Alpha 采用微服务架构，后端 Python/FastAPI，前端 React，使用 K8s 部署"

只返回摘要，不要其他内容。"""

# ============================================
# 关键词提取提示词
# ============================================

KEYWORD_EXTRACTION_PROMPT = """提取文本中的关键词。

文本：{text}

要求：
1. 提取 3-5 个关键词
2. 优先实体名、技术术语
3. 过滤停用词

输出格式：
keyword1, keyword2, keyword3, ...

示例：
- 输入："Project Alpha 的数据库使用 PostgreSQL，缓存层使用 Redis"
- 输出："Project Alpha, PostgreSQL, Redis, 数据库"

只返回关键词，不要其他内容。"""

# ============================================
# 重排序提示词（轻量版）
# ============================================

RERANK_LIGHT_PROMPT = """对结果进行相关性排序。

查询：{query}

结果：
{results}

按相关性排序（1 最相关，{n} 最不相关）。

输出排序后的索引：[3, 1, 5, 2, 4]

只返回索引列表，不要其他内容。"""

# ============================================
# 中文翻译提示词（可选）
# ============================================

TRANSLATE_REASONING_ZH_PROMPT = """将计划推理翻译为中文。

原始推理：
{reasoning}

要求：
1. 准确翻译
2. 保持技术术语英文
3. 简洁明了

输出：
{translated}

只返回翻译结果，不要其他内容。"""

POLISH_ANSWER_ZH_PROMPT = """润色中文回答。

原始回答：
{answer}

用户问题：{query}

要求：
1. 提高可读性
2. 修正语法
3. 添加适当的格式化

输出润色后的回答，不要其他内容。"""

# ============================================
# 工具函数
# ============================================

def build_prompt(template: str, **kwargs) -> str:
    """构建提示词"""
    try:
        return template.format(**kwargs)
    except KeyError as e:
        raise ValueError(f"Missing prompt variable: {e}")


def truncate_blocks(blocks: list, max_blocks: int = 10) -> str:
    """截断记忆块列表用于提示词"""
    if not blocks:
        return "无记忆块"
    
    truncated = blocks[:max_blocks]
    result = []
    for i, block in enumerate(truncated, 1):
        result.append(f"[{i}] {block.title}")
        result.append(f"内容：{block.content[:200]}")
        result.append(f"来源：{block.memory_type.value} (置信度：{block.confidence})")
        result.append("")
    
    return "\n".join(result)
