#!/usr/bin/env python3
"""
REACT循环实时可视化监控器
Reasoning → Acting → Observation → Learning
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path


def print_react_cycle_status():
    """Print current REACT cycle status."""
    
    checkpoint_dir = Path("checkpoints")
    
    # Header
    print(f"\n{'='*70}", file=sys.stderr)
    print(f"🔄 REACT循环实时监控 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    print(f"{'='*70}\n", file=sys.stderr)
    
    if not checkpoint_dir.exists():
        print("⏳ REACT循环初始化中...", file=sys.stderr)
        return
    
    # Find current iteration
    iterations = []
    for item in checkpoint_dir.iterdir():
        if item.is_dir() and item.name.startswith("iter_"):
            iter_num = int(item.name.replace("iter_", ""))
            iterations.append((iter_num, item))
    
    if not iterations:
        print("⏳ 等待第1轮迭代开始...", file=sys.stderr)
        return
    
    iterations.sort()
    current_iter_num, current_iter = iterations[-1]
    
    # Display REACT cycle for current iteration
    print(f"📊 第 {current_iter_num} 轮REACT循环:\n", file=sys.stderr)
    
    # Check each phase
    test_report = current_iter / "test_report.json"
    analysis_file = current_iter / "analysis.json"
    optimizations_file = current_iter / "optimizations.json"
    modifications_file = current_iter / "modifications.json"
    
    # Phase 1: Reasoning (Observation & Analysis)
    print(f"🧠 Phase 1: REASONING (推理分析)", file=sys.stderr)
    if test_report.exists():
        with open(test_report, "r", encoding="utf-8") as f:
            report = json.load(f)
        
        total_ops = report.get("total_crud_ops", 0)
        ok_ops = report.get("http_200_ops", 0)
        recall_total = report.get("recall_total", 0)
        recall_passed = report.get("recall_passed", 0)
        
        crud_rate = (ok_ops / total_ops * 100) if total_ops > 0 else 0
        recall_rate = (recall_passed / recall_total * 100) if recall_total > 0 else 0
        
        print(f"  ✅ 测试结果:", file=sys.stderr)
        print(f"     CRUD通过率: {crud_rate:.1f}% ({ok_ops}/{total_ops})", file=sys.stderr)
        print(f"     召回通过率: {recall_rate:.1f}% ({recall_passed}/{recall_total})", file=sys.stderr)
        
        if analysis_file.exists():
            with open(analysis_file, "r", encoding="utf-8") as f:
                analysis = json.load(f)
            
            metrics = analysis.get("metrics", {})
            failures = analysis.get("failures", {})
            
            print(f"\n  🔍 问题分析:", file=sys.stderr)
            print(f"     总体通过率: {metrics.get('overall_pass_rate', 0)*100:.1f}%", file=sys.stderr)
            print(f"     失败总数: {failures.get('total_failures', 0)}", file=sys.stderr)
            
            by_type = failures.get("by_type", {})
            if by_type:
                print(f"     主要失败类型:", file=sys.stderr)
                for ftype, count in list(by_type.items())[:3]:
                    print(f"       • {ftype}: {count}次", file=sys.stderr)
            
            hints = analysis.get("optimization_hints", [])
            print(f"\n  💡 识别优化机会: {len(hints)}条", file=sys.stderr)
        else:
            print(f"  ⏳ 分析中...", file=sys.stderr)
    else:
        print(f"  ⏳ 测试执行中...", file=sys.stderr)
    
    # Phase 2: Acting (Optimization Generation)
    print(f"\n⚡ Phase 2: ACTING (生成优化方案)", file=sys.stderr)
    if optimizations_file.exists():
        with open(optimizations_file, "r", encoding="utf-8") as f:
            opt_data = json.load(f)
        
        optimizations = opt_data.get("optimizations", [])
        print(f"  ✅ 生成优化建议: {len(optimizations)}条", file=sys.stderr)
        
        for i, opt in enumerate(optimizations[:2]):  # Show top 2
            priority = opt.get("priority", "unknown")
            target = opt.get("target_file", "")
            reason = opt.get("reason", "")
            mod_type = opt.get("modification", "")
            
            print(f"\n  {i+1}. [{priority}] {mod_type.upper()}", file=sys.stderr)
            print(f"     目标: {target}", file=sys.stderr)
            print(f"     原因: {reason[:60]}...", file=sys.stderr)
        
        if len(optimizations) > 2:
            print(f"\n  ... 还有 {len(optimizations)-2} 条优化建议", file=sys.stderr)
    else:
        print(f"  ⏳ 等待分析完成后生成...", file=sys.stderr)
    
    # Phase 3: Acting (Apply Optimizations)
    print(f"\n🔧 Phase 3: ACTING (应用优化)", file=sys.stderr)
    if modifications_file.exists():
        with open(modifications_file, "r", encoding="utf-8") as f:
            mod_data = json.load(f)
        
        modifications = mod_data.get("modifications", [])
        successful = sum(1 for m in modifications if m.get("success"))
        
        print(f"  ✅ 应用修改: {successful}/{len(modifications)}条成功", file=sys.stderr)
        
        for i, mod in enumerate(modifications[:2]):  # Show top 2
            if mod.get("success"):
                target = mod.get("target_file", "")
                mod_type = mod.get("modification_type", "")
                print(f"\n  {i+1}. {mod_type.upper()}", file=sys.stderr)
                print(f"     文件: {target}", file=sys.stderr)
                print(f"     备份: {mod.get('backup_path', 'N/A')[:40]}...", file=sys.stderr)
    else:
        if optimizations_file.exists():
            print(f"  ⏳ 应用优化中...", file=sys.stderr)
        else:
            print(f"  ⏳ 等待优化生成...", file=sys.stderr)
    
    # Phase 4: Learning (Iteration History)
    print(f"\n📚 Phase 4: LEARNING (迭代学习)", file=sys.stderr)
    
    # Load best config
    best_config = checkpoint_dir / "best_config.json"
    if best_config.exists():
        with open(best_config, "r", encoding="utf-8") as f:
            best = json.load(f)
        
        print(f"  🏆 历史最佳:", file=sys.stderr)
        print(f"     迭代: {best.get('iteration', 'N/A')}", file=sys.stderr)
        print(f"     通过率: {best.get('pass_rate', 0)*100:.1f}%", file=sys.stderr)
    
    # Load history
    history_file = checkpoint_dir / "history.json"
    if history_file.exists():
        with open(history_file, "r", encoding="utf-8") as f:
            history_data = json.load(f)
        
        history = history_data.get("history", [])
        if history:
            print(f"\n  📈 学习历史 (最近3轮):", file=sys.stderr)
            for h in history[-3:]:
                iter_num = h.get("iteration", "N/A")
                metrics = h.get("metrics", {})
                pass_rate = metrics.get("overall_pass_rate", 0)*100
                applied = h.get("optimizations_applied", False)
                status = "✅ 已应用" if applied else "⏳ 待应用"
                print(f"     迭代{iter_num}: {pass_rate:.1f}% - {status}", file=sys.stderr)
    
    # Overall progress
    print(f"\n📊 总体进度:", file=sys.stderr)
    print(f"  已完成迭代: {current_iter_num}", file=sys.stderr)
    print(f"  计划迭代: 15轮", file=sys.stderr)
    print(f"  完成度: {current_iter_num/15*100:.1f}%", file=sys.stderr)
    
    print(f"\n{'='*70}\n", file=sys.stderr)


def main():
    """Main monitoring loop."""
    
    print("🚀 REACT循环实时可视化监控器", file=sys.stderr)
    print("每20秒更新一次 (Ctrl+C 退出)\n", file=sys.stderr)
    
    try:
        while True:
            print_react_cycle_status()
            time.sleep(20)
    except KeyboardInterrupt:
        print("\n\n👋 监控已停止", file=sys.stderr)
        print("使用以下命令查看最新状态:", file=sys.stderr)
        print("  python scripts/benchmarks/react_dashboard.py", file=sys.stderr)


if __name__ == "__main__":
    main()
