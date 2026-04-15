#!/usr/bin/env python3
"""
Simplified REACT Loop - Reasoning, Acting, Observation, Learning
持续自动测试和优化记忆服务
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


class SimpleREACTLoop:
    """简化的REACT循环执行器"""
    
    def __init__(self, base_url: str, max_iterations: int = 10):
        self.base_url = base_url
        self.max_iterations = max_iterations
        self.current_iteration = 0
        self.best_pass_rate = 0.0
        self.history = []
        
        # 创建输出目录
        self.output_dir = Path("react_results")
        self.output_dir.mkdir(exist_ok=True)
    
    def log(self, message: str, level: str = "INFO"):
        """记录日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}", file=sys.stderr, flush=True)
    
    def run_test(self) -> dict:
        """运行测试阶段"""
        self.log("🧠 开始测试 (REASONING阶段)")
        
        report_path = self.output_dir / f"iter_{self.current_iteration}_test.json"
        
        cmd = [
            sys.executable,
            "scripts/benchmarks/run_iterative_benchmark.py",
            "--base-url", self.base_url,
            "--per-op-repeats", "3",  # 减少到3次以加快速度
            "--phrase-pool-size", "10",
            "--tiers", "long",
            "--timeout", "90",
            "--no-stream",
            "--report-json", str(report_path),
        ]
        
        self.log(f"执行命令: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,  # 10分钟超时
                cwd=Path.cwd(),
            )
            
            if result.returncode != 0:
                self.log(f"测试失败: {result.stderr[-200:]}", "ERROR")
                return {}
            
            if report_path.exists():
                with open(report_path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except subprocess.TimeoutExpired:
            self.log("测试超时", "ERROR")
            return {}
        except Exception as e:
            self.log(f"测试异常: {str(e)}", "ERROR")
            return {}
        
        return {}
    
    def analyze_results(self, test_report: dict) -> dict:
        """分析结果阶段"""
        self.log("📊 分析结果 (OBSERVATION阶段)")
        
        if not test_report:
            self.log("无测试结果可分析", "WARN")
            return {}
        
        # 计算关键指标
        total_ops = test_report.get("total_crud_ops", 0)
        ok_ops = test_report.get("http_200_ops", 0)
        recall_total = test_report.get("recall_total", 0)
        recall_passed = test_report.get("recall_passed", 0)
        
        crud_rate = (ok_ops / total_ops) if total_ops > 0 else 0
        recall_rate = (recall_passed / recall_total) if recall_total > 0 else 0
        overall_rate = (crud_rate * 0.6 + recall_rate * 0.4)  # 加权平均
        
        # 识别主要问题
        failures = test_report.get("failures_sample", [])
        failure_types = {}
        for f in failures:
            op = f.get("op", "unknown")
            failure_types[op] = failure_types.get(op, 0) + 1
        
        analysis = {
            "iteration": self.current_iteration,
            "crud_pass_rate": crud_rate,
            "recall_pass_rate": recall_rate,
            "overall_pass_rate": overall_rate,
            "total_failures": len(failures),
            "failure_by_type": failure_types,
            "timestamp": datetime.now().isoformat(),
        }
        
        # 保存分析结果
        analysis_path = self.output_dir / f"iter_{self.current_iteration}_analysis.json"
        analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        self.log(f"总体通过率: {overall_rate*100:.1f}% (CRUD: {crud_rate*100:.1f}%, 召回: {recall_rate*100:.1f}%)")
        self.log(f"失败次数: {len(failures)}")
        
        return analysis
    
    def generate_optimization(self, analysis: dict) -> list:
        """生成优化方案 (ACTING阶段)"""
        self.log("⚡ 生成优化方案 (ACTING阶段)")
        
        if not analysis:
            return []
        
        optimizations = []
        
        # 基于分析结果生成优化建议
        failure_by_type = analysis.get("failure_by_type", {})
        overall_rate = analysis.get("overall_pass_rate", 0)
        
        # 针对常见问题的优化建议
        if overall_rate < 0.8:
            optimizations.append({
                "type": "prompt_optimization",
                "target": "app/prompts/interpreter_prompts.py",
                "reason": f"总体通过率偏低 ({overall_rate*100:.1f}%)",
                "action": "增强提示词的精确度和完整性要求",
                "priority": "high"
            })
        
        if failure_by_type.get("read", 0) > 0:
            optimizations.append({
                "type": "recall_optimization",
                "target": "app/prompts/interpreter_prompts.py",
                "reason": "读取操作失败较多",
                "action": "优化召回策略，增加多层检索",
                "priority": "high"
            })
        
        if failure_by_type.get("update", 0) > 0:
            optimizations.append({
                "type": "update_optimization",
                "target": "app/prompts/formatter_prompts.py",
                "reason": "更新操作失败较多",
                "action": "增强更新操作的精确性和验证",
                "priority": "medium"
            })
        
        # 保存优化建议
        opt_path = self.output_dir / f"iter_{self.current_iteration}_optimizations.json"
        opt_data = {
            "iteration": self.current_iteration,
            "optimizations": optimizations,
            "timestamp": datetime.now().isoformat(),
        }
        opt_path.write_text(json.dumps(opt_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        self.log(f"生成 {len(optimizations)} 条优化建议")
        
        return optimizations
    
    def apply_optimization(self, optimizations: list) -> bool:
        """应用优化 (LEARNING阶段)"""
        self.log("🔧 应用优化 (LEARNING阶段)")
        
        if not optimizations:
            self.log("无优化需要应用")
            return False
        
        # 在这个简化版本中，我们只记录优化建议，不自动应用
        # 用户可以手动查看优化建议并决定是否应用
        
        applied_count = 0
        for i, opt in enumerate(optimizations):
            self.log(f"优化 {i+1}: {opt.get('type', 'unknown')} - {opt.get('action', 'N/A')}")
            self.log(f"  目标: {opt.get('target', 'N/A')}")
            self.log(f"  原因: {opt.get('reason', 'N/A')}")
            applied_count += 1
        
        # 保存应用记录
        apply_path = self.output_dir / f"iter_{self.current_iteration}_applied.json"
        apply_data = {
            "iteration": self.current_iteration,
            "applied_count": applied_count,
            "optimizations": optimizations,
            "timestamp": datetime.now().isoformat(),
        }
        apply_path.write_text(json.dumps(apply_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        return applied_count > 0
    
    def save_checkpoint(self, analysis: dict):
        """保存检查点"""
        state = {
            "iteration": self.current_iteration,
            "best_pass_rate": self.best_pass_rate,
            "history": self.history[-5:],  # 保存最近5轮
            "timestamp": datetime.now().isoformat(),
        }
        
        state_path = self.output_dir / "state.json"
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    def run_iteration(self):
        """运行单次REACT迭代"""
        self.current_iteration += 1
        
        self.log("="*60)
        self.log(f"🔄 开始第 {self.current_iteration}/{self.max_iterations} 轮REACT迭代")
        self.log("="*60)
        
        # Phase 1: Reasoning - 运行测试
        test_report = self.run_test()
        
        # Phase 2: Observation - 分析结果
        analysis = self.analyze_results(test_report)
        
        if not analysis:
            self.log("本轮迭代失败，跳过", "ERROR")
            return False
        
        # Phase 3: Acting - 生成优化方案
        optimizations = self.generate_optimization(analysis)
        
        # Phase 4: Acting - 应用优化
        applied = self.apply_optimization(optimizations)
        
        # Phase 5: Learning - 记录历史
        self.history.append({
            "iteration": self.current_iteration,
            "analysis": analysis,
            "optimizations_count": len(optimizations),
            "applied": applied,
        })
        
        # 更新最佳记录
        current_rate = analysis.get("overall_pass_rate", 0)
        if current_rate > self.best_pass_rate:
            self.best_pass_rate = current_rate
            self.log(f"🏆 新的最佳通过率: {self.best_pass_rate*100:.1f}%")
        
        # 保存检查点
        self.save_checkpoint(analysis)
        
        self.log(f"✅ 第 {self.current_iteration} 轮迭代完成")
        
        return True
    
    def should_continue(self) -> bool:
        """判断是否继续"""
        if self.current_iteration >= self.max_iterations:
            self.log(f"达到最大迭代次数 ({self.max_iterations})")
            return False
        
        # 检查改进情况
        if len(self.history) >= 2:
            current_rate = self.history[-1]["analysis"].get("overall_pass_rate", 0)
            prev_rate = self.history[-2]["analysis"].get("overall_pass_rate", 0)
            improvement = current_rate - prev_rate
            
            if improvement < 0.01 and self.current_iteration > 3:  # 改进小于1%且已运行3轮以上
                self.log(f"改进不明显 ({improvement*100:.1f}%)，停止迭代")
                return False
        
        return True
    
    def run(self):
        """运行完整的REACT循环"""
        self.log("🚀 REACT循环启动")
        self.log(f"配置: max_iterations={self.max_iterations}, base_url={self.base_url}")
        
        while self.should_continue():
            try:
                success = self.run_iteration()
                if not success and self.current_iteration == 1:
                    self.log("首轮迭代失败，可能是配置问题，停止循环", "ERROR")
                    break
                
                time.sleep(2)  # 迭代间短暂休息
            except KeyboardInterrupt:
                self.log("\n用户中断，停止循环")
                break
            except Exception as e:
                self.log(f"迭代异常: {str(e)}", "ERROR")
                break
        
        # 最终报告
        self.log("="*60)
        self.log("🎉 REACT循环完成")
        self.log("="*60)
        self.log(f"总迭代次数: {self.current_iteration}")
        self.log(f"最佳通过率: {self.best_pass_rate*100:.1f}%")
        self.log(f"结果目录: {self.output_dir}")


def main():
    parser = argparse.ArgumentParser(description="简化的REACT循环执行器")
    parser.add_argument("--base-url", default=os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    parser.add_argument("--max-iterations", type=int, default=10, help="最大迭代次数")
    args = parser.parse_args()
    
    loop = SimpleREACTLoop(args.base_url, args.max_iterations)
    loop.run()


if __name__ == "__main__":
    sys.exit(main())
