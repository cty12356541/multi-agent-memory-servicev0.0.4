#!/usr/bin/env python3
"""
Monitor script for reinforcement learning loop.
Provides real-time progress updates and analysis.
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path


def print_progress_report():
    """Print current progress of the reinforcement learning loop."""
    
    checkpoint_dir = Path("checkpoints")
    
    if not checkpoint_dir.exists():
        print("🔄 优化循环尚未启动", file=sys.stderr)
        return
    
    # Check for current iteration
    max_iter = 0
    current_iter = None
    
    for item in checkpoint_dir.iterdir():
        if item.is_dir() and item.name.startswith("iter_"):
            iter_num = int(item.name.replace("iter_", ""))
            if iter_num > max_iter:
                max_iter = iter_num
                current_iter = item
    
    if not current_iter:
        print("⏳ 正在初始化第1轮迭代...", file=sys.stderr)
        return
    
    # Load current iteration state
    state_file = current_iter / "state.json"
    test_report = current_iter / "test_report.json"
    analysis_file = current_iter / "analysis.json"
    optimizations_file = current_iter / "optimizations.json"
    
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"📊 优化循环进度报告 - {datetime.now().strftime('%H:%M:%S')}", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    
    # Iteration info
    if state_file.exists():
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        print(f"🔄 当前迭代: {state.get('iteration', 'N/A')}", file=sys.stderr)
        print(f"🏆 最佳通过率: {state.get('best_pass_rate', 0):.3f} (迭代 {state.get('best_iteration', 'N/A')})", file=sys.stderr)
    
    # Test results
    if test_report.exists():
        with open(test_report, "r", encoding="utf-8") as f:
            report = json.load(f)
        
        total_ops = report.get("total_crud_ops", 0)
        ok_ops = report.get("http_200_ops", 0)
        recall_total = report.get("recall_total", 0)
        recall_passed = report.get("recall_passed", 0)
        
        print(f"\n📈 测试结果:", file=sys.stderr)
        print(f"  CRUD通过率: {ok_ops}/{total_ops} ({ok_ops/total_ops*100 if total_ops > 0 else 0:.1f}%)", file=sys.stderr)
        print(f"  召回通过率: {recall_passed}/{recall_total} ({recall_passed/recall_total*100 if recall_total > 0 else 0:.1f}%)", file=sys.stderr)
        
        # Latency info
        latency_by_op = report.get("latency_ms_by_op", {})
        if latency_by_op:
            print(f"  平均延迟:", file=sys.stderr)
            for op, stats in latency_by_op.items():
                avg_ms = stats.get("avg_ms", 0)
                print(f"    {op}: {avg_ms/1000:.1f}秒", file=sys.stderr)
    
    # Analysis results
    if analysis_file.exists():
        with open(analysis_file, "r", encoding="utf-8") as f:
            analysis = json.load(f)
        
        metrics = analysis.get("metrics", {})
        failures = analysis.get("failures", {})
        hints = analysis.get("optimization_hints", [])
        
        print(f"\n🔍 分析结果:", file=sys.stderr)
        print(f"  总体通过率: {metrics.get('overall_pass_rate', 0)*100:.1f}%", file=sys.stderr)
        print(f"  失败总数: {failures.get('total_failures', 0)}", file=sys.stderr)
        
        by_type = failures.get("by_type", {})
        if by_type:
            print(f"  失败类型分布:", file=sys.stderr)
            for ftype, count in list(by_type.items())[:5]:
                print(f"    {ftype}: {count}", file=sys.stderr)
    
    # Optimizations
    if optimizations_file.exists():
        with open(optimizations_file, "r", encoding="utf-8") as f:
            opt_data = json.load(f)
        
        optimizations = opt_data.get("optimizations", [])
        print(f"\n⚡ 生成优化建议: {len(optimizations)}条", file=sys.stderr)
        
        for i, opt in enumerate(optimizations[:3]):  # Show top 3
            priority = opt.get("priority", "unknown")
            target = opt.get("target_file", "")
            reason = opt.get("reason", "")
            print(f"  {i+1}. [{priority}] {target}", file=sys.stderr)
            print(f"     原因: {reason[:80]}...", file=sys.stderr)
        
        if len(optimizations) > 3:
            print(f"  ... 还有 {len(optimizations)-3} 条优化建议", file=sys.stderr)
    
    # Check for modifications
    modifications_file = current_iter / "modifications.json"
    if modifications_file.exists():
        with open(modifications_file, "r", encoding="utf-8") as f:
            mod_data = json.load(f)
        
        mods = mod_data.get("modifications", [])
        if mods:
            print(f"\n✅ 已应用修改: {len(mods)}条", file=sys.stderr)
    
    print(f"{'='*60}\n", file=sys.stderr)


def main():
    """Main monitoring loop."""
    
    print("🚀 强化学习优化循环监控器启动", file=sys.stderr)
    print("每30秒更新一次进度报告 (Ctrl+C 退出)\n", file=sys.stderr)
    
    try:
        while True:
            print_progress_report()
            time.sleep(30)
    except KeyboardInterrupt:
        print("\n\n👋 监控已停止", file=sys.stderr)
        print("使用以下命令查看最新状态:", file=sys.stderr)
        print("  python scripts/benchmarks/monitor_loop.py", file=sys.stderr)


if __name__ == "__main__":
    main()
