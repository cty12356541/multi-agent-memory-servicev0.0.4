#!/usr/bin/env python3
"""
Benchmark optimizer for reinforcement learning loop.
Generates optimization suggestions and code modifications based on analysis results.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List


# Predefined optimization templates
OPTIMIZATION_TEMPLATES = {
    "fact_precision": {
        "target_file": "app/prompts/interpreter_prompts.py",
        "target_section": "INTERPRETER_SYSTEM_PROMPT",
        "modification": "add",
        "content": """

## 实体属性提取增强规则（自动优化添加）
- **数字/ID处理**：所有数字、ID、代码必须保持原样，禁止格式化或补零
- **日期处理**：日期必须保持原格式（YYYY-MM-DD、YYYY/MM/DD等），禁止转换
- **专有名词**：项目代号、人名、产品名等必须完全保留原文
- **金额数值**：预算、价格等数值必须保持精确，禁止四舍五入
- **示例纠正**：
  - ❌ 错误："预算428万" → ✅ 正确："预算4280000元"
  - ❌ 错误："2026/04/14" → ✅ 正确："2026-04-14"
  - ❌ 错误："ATLAS" → ✅ 正确："MEGA-ATLAS-{run_id}"
""",
        "priority": "high",
    },
    "relation_extraction": {
        "target_file": "app/prompts/interpreter_prompts.py",
        "target_section": "INTERPRETER_SYSTEM_PROMPT",
        "modification": "enhance",
        "content": """

### 图谱查询强化（自动优化增强）
对于涉及实体关系的请求（"A和B的关系"、"谁认识谁"、"X的上级是谁"），必须：

1. **召回阶段**：
   - 优先查询 `long_term_graph`
   - 同时查询 `long_term_relational` 获取实体属性
   - 辅以 `mid_term` 日志补充信息

2. **写入阶段**：
   - 即使图谱为空，也要在 `write_steps` 中记录关系元数据
   - 确保提取 `graph_source_name`、`graph_target_name`、`graph_relation_type`
   - 关系类型规范化：上下级、同事、合作、依赖等

3. **示例纠正**：
   - 问题："A和B什么关系？"
   - 召回步骤必须包含：`{"layer": "long_term_graph", "filters": {"query_terms": ["A", "B"]}}`
""",
        "priority": "high",
    },
    "semantic_recall": {
        "target_file": "app/prompts/interpreter_prompts.py",
        "target_section": "INTERPRETER_SYSTEM_PROMPT",
        "modification": "enhance",
        "content": """

### 语义检索优化（自动优化增强）
对于模糊查询或知识检索请求（"关于XX的信息"、"相关内容"），必须：

1. **召回策略**：
   - 优先使用 `long_term_vector` 进行语义搜索
   - `top_k` 设置为 20（而非默认的10）
   - 辅以 `mid_term` 日志提供近期上下文

2. **查询扩展**：
   - 从用户问题中提取关键词作为 `filters.query_terms`
   - 如果问题包含实体名，添加到 `filters.entity_names`
   - 考虑同义词扩展（如"预算"→"经费"、"资金"）

3. **示例纠正**：
   - 问题："关于Atlas项目的信息"
   - 召回步骤：`{"layer": "long_term_vector", "top_k": 20, "filters": {"query_terms": ["Atlas", "项目"]}}`
""",
        "priority": "medium",
    },
    "timeout_handling": {
        "target_file": "app/core/config.py",
        "target_section": "orchestration",
        "modification": "enhance",
        "content": """
  "llm_timeout_s": 180.0,  # 增加到180秒（从120秒提升）
  "llm_max_retries": 2,    # 增加重试次数
""",
        "priority": "medium",
    },
    "formatter_precision": {
        "target_file": "app/prompts/formatter_prompts.py",
        "target_section": "FORMATTER_SYSTEM_PROMPT",
        "modification": "add",
        "content": """

## 格式化精度要求（自动优化添加）
- **禁止编造**：不要为缺失的字段生成假数据，直接省略或标注"未提供"
- **精确引用**：引用原始数据时，数字、日期、ID必须完全一致
- **避免干扰**：不要使用噪声日志中的伪名称、假ID
- **简洁原则**：去除冗余描述，保留核心信息
""",
        "priority": "high",
    },
}


def generate_optimizations(analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Generate optimization suggestions based on analysis results."""
    
    optimizations = []
    hints = analysis.get("optimization_hints", [])
    failures = analysis.get("failures", {})
    
    # Map issues to predefined optimization templates
    applied_categories = set()
    
    for hint in hints:
        category = hint.get("category", "")
        target = hint.get("target", "")
        issue = hint.get("issue", "")
        
        # Skip if already handled
        hint_key = f"{category}:{target}"
        if hint_key in applied_categories:
            continue
        applied_categories.add(hint_key)
        
        # Match hint to optimization template
        if "关系型事实" in issue or "实体属性" in issue:
            if "fact_precision" not in applied_categories:
                template = OPTIMIZATION_TEMPLATES["fact_precision"].copy()
                template["reason"] = issue
                template["source_hint"] = hint
                optimizations.append(template)
                applied_categories.add("fact_precision")
        
        elif "图谱" in issue or "关系" in issue:
            if "relation_extraction" not in applied_categories:
                template = OPTIMIZATION_TEMPLATES["relation_extraction"].copy()
                template["reason"] = issue
                template["source_hint"] = hint
                optimizations.append(template)
                applied_categories.add("relation_extraction")
        
        elif "语义" in issue or "向量" in issue or "召回" in issue:
            if "semantic_recall" not in applied_categories:
                template = OPTIMIZATION_TEMPLATES["semantic_recall"].copy()
                template["reason"] = issue
                template["source_hint"] = hint
                optimizations.append(template)
                applied_categories.add("semantic_recall")
        
        elif "超时" in issue or "延迟" in issue:
            if "timeout_handling" not in applied_categories:
                template = OPTIMIZATION_TEMPLATES["timeout_handling"].copy()
                template["reason"] = issue
                template["source_hint"] = hint
                optimizations.append(template)
                applied_categories.add("timeout_handling")
        
        elif "禁止" in issue or "干扰" in issue:
            if "formatter_precision" not in applied_categories:
                template = OPTIMIZATION_TEMPLATES["formatter_precision"].copy()
                template["reason"] = issue
                template["source_hint"] = hint
                optimizations.append(template)
                applied_categories.add("formatter_precision")
    
    # Generate custom optimizations for unmatched hints
    for hint in hints:
        if hint.get("category") == "prompt" and hint.get("target") == "interpreter_prompts.py":
            # Check if already handled by templates
            hint_target = hint.get("target", "")
            already_handled = any(
                opt.get("target_file") == hint_target
                for opt in optimizations
            )
            if not already_handled:
                optimizations.append({
                    "target_file": hint.get("target", ""),
                    "target_section": "INTERPRETER_SYSTEM_PROMPT",
                    "modification": "add",
                    "content": f"\n## 优化建议（自动生成）\n{hint.get('suggestion', '')}\n",
                    "priority": hint.get("priority", "medium"),
                    "reason": hint.get("issue", ""),
                    "source_hint": hint,
                })
    
    return optimizations


def prioritize_optimizations(optimizations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sort optimizations by priority."""
    
    priority_order = {"high": 0, "medium": 1, "low": 2}
    
    return sorted(
        optimizations,
        key=lambda x: priority_order.get(x.get("priority", "low"), 3)
    )


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python bench_optimizer.py <analysis_json_file>", file=sys.stderr)
        print("Example: python bench_optimizer.py checkpoints/iter_1/analysis.json", file=sys.stderr)
        return 1
    
    analysis_path = sys.argv[1]
    
    with open(analysis_path, "r", encoding="utf-8") as f:
        analysis = json.load(f)
    
    # Generate optimizations
    optimizations = generate_optimizations(analysis)
    optimizations = prioritize_optimizations(optimizations)
    
    result = {
        "iteration": analysis.get("iteration", 0),
        "timestamp": analysis.get("timestamp", ""),
        "analysis_summary": {
            "overall_pass_rate": analysis.get("metrics", {}).get("overall_pass_rate", 0),
            "total_failures": analysis.get("failures", {}).get("total_failures", 0),
        },
        "optimizations_count": len(optimizations),
        "optimizations": optimizations,
    }
    
    # Save optimizations
    output_path = Path(analysis_path).parent / "optimizations.json"
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
