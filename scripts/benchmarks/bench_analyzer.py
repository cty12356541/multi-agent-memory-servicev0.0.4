#!/usr/bin/env python3
"""
Benchmark result analyzer for reinforcement learning loop.
Analyzes test results to identify failure patterns and optimization opportunities.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List


def analyze_test_results(report: Dict[str, Any], iteration: int) -> Dict[str, Any]:
    """Analyze benchmark test results and identify optimization opportunities."""
    
    # Extract basic metrics
    total_ops = report.get("total_crud_ops", 0)
    ok_ops = report.get("http_200_ops", 0)
    recall_total = report.get("recall_total", 0)
    recall_passed = report.get("recall_passed", 0)
    
    overall_pass_rate = (ok_ops + recall_passed) / (total_ops + recall_total) if (total_ops + recall_total) > 0 else 0.0
    crud_pass_rate = ok_ops / total_ops if total_ops > 0 else 0.0
    recall_pass_rate = recall_passed / recall_total if recall_total > 0 else 0.0
    
    # Analyze latency
    latency_by_op = report.get("latency_ms_by_op", {})
    avg_latencies = {}
    for op, stats in latency_by_op.items():
        avg_latencies[op] = stats.get("avg_ms", 0)
    avg_latency_ms = sum(avg_latencies.values()) / len(avg_latencies) if avg_latencies else 0
    
    # Analyze failures by type and layer
    failures = report.get("failures_sample", [])
    recall_results = report.get("recall_results", [])
    
    failure_by_type = defaultdict(int)
    failure_by_layer = defaultdict(int)
    failure_by_tier = defaultdict(int)
    
    # Analyze CRUD failures
    for fail in failures:
        tier = fail.get("tier", "unknown")
        op = fail.get("op", "unknown")
        status = fail.get("status", 0)
        
        failure_by_tier[tier] += 1
        
        # Classify failure type
        if status == 500:
            failure_by_type["server_error"] += 1
        elif status == 400:
            failure_by_type["bad_request"] += 1
        elif status == 408:
            failure_by_type["timeout"] += 1
        else:
            failure_by_type[f"{op}_error"] += 1
    
    # Analyze recall failures
    for recall in recall_results:
        if not recall.get("passed", False):
            shape = recall.get("shape", "unknown")
            failure_by_layer[shape] += 1
            
            # Classify recall failure type
            expected_terms = recall.get("expected_terms", [])
            found_terms = recall.get("found_terms", [])
            forbidden_found = recall.get("forbidden_found", [])
            
            if forbidden_found:
                failure_by_type["forbidden_terms_found"] += 1
            elif len(found_terms) < len(expected_terms) * 0.5:
                failure_by_type["poor_recall"] += 1
            else:
                failure_by_type["partial_recall"] += 1
    
    # Generate optimization hints
    optimization_hints = []
    
    # Check for high failure rates in specific operations
    op_ok_counts = report.get("op_ok_counts", {})
    total_by_op = total_ops // 4 if total_ops > 0 else 0  # Assuming equal distribution
    
    for op, count in op_ok_counts.items():
        if total_by_op > 0:
            fail_rate = 1 - (count / total_by_op)
            if fail_rate > 0.15:  # More than 15% failure rate
                optimization_hints.append({
                    "priority": "high" if fail_rate > 0.3 else "medium",
                    "category": "operation",
                    "target": f"operation_{op}",
                    "issue": f"{op}操作失败率过高: {fail_rate*100:.1f}%",
                    "suggestion": f"检查{op}操作的提示词和逻辑，考虑简化流程或增加错误处理"
                })
    
    # Check for recall issues by layer
    for layer, count in failure_by_layer.items():
        if count > 3:  # More than 3 failures in a layer
            if layer == "A_fact":
                optimization_hints.append({
                    "priority": "high",
                    "category": "prompt",
                    "target": "interpreter_prompts.py",
                    "issue": "关系型事实层召回失败较多",
                    "suggestion": "增强 INTERPRETER_SYSTEM_PROMPT 中的实体属性提取规则，强调精确匹配"
                })
            elif layer == "B_relation":
                optimization_hints.append({
                    "priority": "high",
                    "category": "prompt",
                    "target": "interpreter_prompts.py",
                    "issue": "图谱关系层召回失败较多",
                    "suggestion": "增强 INTERPRETER_SYSTEM_PROMPT 中的关系提取规则，确保关系元数据正确记录"
                })
            elif layer == "C_vector":
                optimization_hints.append({
                    "priority": "medium",
                    "category": "prompt",
                    "target": "interpreter_prompts.py",
                    "issue": "语义向量层召回失败较多",
                    "suggestion": "优化语义检索策略，考虑调整top_k或增强问题理解"
                })
    
    # Check for timeout issues
    if avg_latency_ms > 90000:  # More than 90 seconds average
        optimization_hints.append({
            "priority": "medium",
            "category": "performance",
            "target": "config",
            "issue": f"平均延迟过高: {avg_latency_ms/1000:.1f}秒",
            "suggestion": "考虑增加超时时间或优化LLM调用策略"
        })
    
    # Check for specific error patterns
    if failure_by_type.get("timeout", 0) > 5:
        optimization_hints.append({
            "priority": "high",
            "category": "performance",
            "target": "config",
            "issue": f"超时错误过多: {failure_by_type['timeout']}次",
            "suggestion": "增加超时配置或检查后端服务性能"
        })
    
    if failure_by_type.get("forbidden_terms_found", 0) > 2:
        optimization_hints.append({
            "priority": "high",
            "category": "prompt",
            "target": "formatter_prompts.py",
            "issue": "召回结果中包含禁止词汇",
            "suggestion": "增强格式化提示词，明确禁止使用干扰词汇"
        })
    
    if failure_by_type.get("poor_recall", 0) > 5:
        optimization_hints.append({
            "priority": "high",
            "category": "prompt",
            "target": "interpreter_prompts.py",
            "issue": "召回率过低，关键词汇缺失",
            "suggestion": "增强召回步骤提示词，确保查询所有相关层级"
        })
    
    # Build analysis result
    analysis = {
        "iteration": iteration,
        "timestamp": report.get("timestamp", ""),
        "metrics": {
            "overall_pass_rate": round(overall_pass_rate, 3),
            "crud_pass_rate": round(crud_pass_rate, 3),
            "recall_pass_rate": round(recall_pass_rate, 3),
            "avg_latency_ms": round(avg_latency_ms, 2),
            "total_operations": total_ops + recall_total,
        },
        "failures": {
            "by_type": dict(failure_by_type),
            "by_layer": dict(failure_by_layer),
            "by_tier": dict(failure_by_tier),
            "total_failures": len(failures) + sum(1 for r in recall_results if not r.get("passed", False)),
        },
        "optimization_hints": optimization_hints,
        "raw_report": report,
    }
    
    return analysis


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python bench_analyzer.py <report_json_file> [iteration]", file=sys.stderr)
        print("Example: python bench_analyzer.py reports/iterative_benchmark_latest.json 1", file=sys.stderr)
        return 1
    
    report_path = sys.argv[1]
    iteration = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    
    with open(report_path, "r", encoding="utf-8") as f:
        report = json.load(f)
    
    analysis = analyze_test_results(report, iteration)
    
    # Save analysis
    output_path = Path(report_path).parent / f"analysis_iter_{iteration}.json"
    output_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    print(json.dumps(analysis, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
