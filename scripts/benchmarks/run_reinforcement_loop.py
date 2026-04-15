#!/usr/bin/env python3
"""
Reinforcement learning loop controller for automated testing optimization.
Coordinates the entire iterative optimization process with checkpoint support.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class ReinforcementLoop:
    """Manages the iterative optimization loop."""
    
    def __init__(
        self,
        base_url: str,
        max_iterations: int,
        improvement_threshold: float,
        checkpoint_dir: Path,
        auto_apply: bool = True,
    ):
        self.base_url = base_url
        self.max_iterations = max_iterations
        self.improvement_threshold = improvement_threshold
        self.checkpoint_dir = checkpoint_dir
        self.auto_apply = auto_apply
        
        self.current_iteration = 0
        self.history: List[Dict[str, Any]] = []
        self.best_pass_rate = 0.0
        self.best_iteration = 0
        
        # Ensure checkpoint directory exists
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    
    def load_checkpoint(self, resume_from: Optional[Path] = None) -> bool:
        """Load from existing checkpoint or initialize new run."""
        
        if resume_from:
            checkpoint_path = Path(resume_from)
            if not checkpoint_path.exists():
                print(f"Checkpoint not found: {checkpoint_path}", file=sys.stderr)
                return False
            
            # Load checkpoint data
            state_file = checkpoint_path / "state.json"
            if state_file.exists():
                with open(state_file, "r", encoding="utf-8") as f:
                    state = json.load(f)
                
                self.current_iteration = state.get("iteration", 0)
                self.history = state.get("history", [])
                self.best_pass_rate = state.get("best_pass_rate", 0.0)
                self.best_iteration = state.get("best_iteration", 0)
                
                print(f"Resumed from iteration {self.current_iteration}", file=sys.stderr)
                return True
        
        # Initialize new run
        return True
    
    def save_checkpoint(self, iteration: int) -> Path:
        """Save current state to checkpoint directory."""
        
        iter_dir = self.checkpoint_dir / f"iter_{iteration}"
        iter_dir.mkdir(parents=True, exist_ok=True)
        
        state = {
            "iteration": iteration,
            "best_pass_rate": self.best_pass_rate,
            "best_iteration": self.best_iteration,
            "history": self.history,
            "timestamp": datetime.now().isoformat(),
        }
        
        state_file = iter_dir / "state.json"
        state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        # Also save to main checkpoint dir
        main_state = self.checkpoint_dir / "state.json"
        main_state.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        return iter_dir
    
    def run_test(self, iteration: int) -> Dict[str, Any]:
        """Execute the benchmark test for current iteration."""
        
        print(f"\n=== Iteration {iteration}: Running Tests ===", file=sys.stderr)
        
        report_path = self.checkpoint_dir / f"iter_{iteration}" / "test_report.json"
        
        cmd = [
            sys.executable,
            "scripts/benchmarks/run_iterative_benchmark.py",
            "--base-url", self.base_url,
            "--per-op-repeats", "10",  # Smaller for iterative mode
            "--phrase-pool-size", "20",
            "--report-json", str(report_path),
        ]
        
        print(f"Running: {' '.join(cmd)}", file=sys.stderr)
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=Path.cwd(),
        )
        
        if result.returncode != 0:
            print(f"Test failed with return code {result.returncode}", file=sys.stderr)
            print(f"STDERR: {result.stderr}", file=sys.stderr)
            return {}
        
        # Load and return test report
        if report_path.exists():
            with open(report_path, "r", encoding="utf-8") as f:
                return json.load(f)
        
        return {}
    
    def analyze_results(self, iteration: int, test_report: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze test results and generate optimization hints."""
        
        print(f"\n=== Iteration {iteration}: Analyzing Results ===", file=sys.stderr)
        
        # Save test report
        iter_dir = self.checkpoint_dir / f"iter_{iteration}"
        test_report_path = iter_dir / "test_report.json"
        test_report_path.write_text(json.dumps(test_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        # Run analyzer
        analysis_path = iter_dir / "analysis.json"
        cmd = [
            sys.executable,
            "scripts/benchmarks/bench_analyzer.py",
            str(test_report_path),
            str(iteration),
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=Path.cwd(),
        )
        
        if result.returncode != 0 or not analysis_path.exists():
            print("Analysis failed", file=sys.stderr)
            return {}
        
        with open(analysis_path, "r", encoding="utf-8") as f:
            return json.load(f)
    
    def generate_optimizations(self, iteration: int, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate optimization suggestions based on analysis."""
        
        print(f"\n=== Iteration {iteration}: Generating Optimizations ===", file=sys.stderr)
        
        # Save analysis
        iter_dir = self.checkpoint_dir / f"iter_{iteration}"
        analysis_path = iter_dir / "analysis.json"
        analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        # Run optimizer
        optimizations_path = iter_dir / "optimizations.json"
        cmd = [
            sys.executable,
            "scripts/benchmarks/bench_optimizer.py",
            str(analysis_path),
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=Path.cwd(),
        )
        
        if result.returncode != 0 or not optimizations_path.exists():
            print("Optimization generation failed", file=sys.stderr)
            return []
        
        with open(optimizations_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        return data.get("optimizations", [])
    
    def apply_optimizations(self, iteration: int, optimizations: List[Dict[str, Any]]) -> bool:
        """Apply optimizations to codebase."""
        
        if not self.auto_apply:
            print(f"\n=== Iteration {iteration}: Skipping Optimization Application (auto-apply disabled) ===", file=sys.stderr)
            return False
        
        if not optimizations:
            print(f"\n=== Iteration {iteration}: No Optimizations to Apply ===", file=sys.stderr)
            return False
        
        print(f"\n=== Iteration {iteration}: Applying {len(optimizations)} Optimizations ===", file=sys.stderr)
        
        # Save optimizations
        iter_dir = self.checkpoint_dir / f"iter_{iteration}"
        optimizations_data = {
            "iteration": iteration,
            "optimizations": optimizations,
        }
        optimizations_path = iter_dir / "optimizations.json"
        optimizations_path.write_text(json.dumps(optimizations_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        # Run modifier
        cmd = [
            sys.executable,
            "scripts/benchmarks/bench_modifier.py",
            str(optimizations_path),
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=Path.cwd(),
        )
        
        if result.returncode != 0:
            print(f"Optimization application failed: {result.stderr}", file=sys.stderr)
            return False
        
        print("Optimizations applied successfully", file=sys.stderr)
        return True
    
    def should_continue(self, iteration: int, metrics: Dict[str, Any]) -> bool:
        """Check if loop should continue based on improvement."""
        
        if iteration >= self.max_iterations:
            print(f"\nReached maximum iterations ({self.max_iterations})", file=sys.stderr)
            return False
        
        current_pass_rate = metrics.get("overall_pass_rate", 0.0)
        
        # Update best
        if current_pass_rate > self.best_pass_rate:
            improvement = current_pass_rate - self.best_pass_rate
            self.best_pass_rate = current_pass_rate
            self.best_iteration = iteration
            
            print(f"\nNew best pass rate: {current_pass_rate:.3f} (improvement: {improvement:.3f})", file=sys.stderr)
            
            # Save best config
            best_config = self.checkpoint_dir / "best_config.json"
            best_config.write_text(json.dumps({
                "iteration": iteration,
                "pass_rate": current_pass_rate,
                "metrics": metrics,
                "timestamp": datetime.now().isoformat(),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            # Check improvement threshold
            if iteration > 1:  # Allow first iteration to always run
                last_pass_rate = self.history[-1].get("metrics", {}).get("overall_pass_rate", 0.0) if self.history else 0.0
                improvement = current_pass_rate - last_pass_rate
                
                if improvement < self.improvement_threshold:
                    print(f"\nImprovement below threshold ({improvement:.3f} < {self.improvement_threshold})", file=sys.stderr)
                    print("Stopping loop", file=sys.stderr)
                    return False
        
        return True
    
    def run(self, resume_from: Optional[Path] = None) -> int:
        """Run the complete reinforcement learning loop."""
        
        # Load checkpoint or initialize
        if not self.load_checkpoint(resume_from):
            return 1
        
        # Run iterations
        while self.current_iteration < self.max_iterations:
            self.current_iteration += 1
            iteration = self.current_iteration
            
            print(f"\n{'='*60}", file=sys.stderr)
            print(f"Starting Iteration {iteration}/{self.max_iterations}", file=sys.stderr)
            print(f"{'='*60}", file=sys.stderr)
            
            # Step 1: Run tests
            test_report = self.run_test(iteration)
            if not test_report:
                print("Test execution failed", file=sys.stderr)
                break
            
            # Step 2: Analyze results
            analysis = self.analyze_results(iteration, test_report)
            if not analysis:
                print("Analysis failed", file=sys.stderr)
                break
            
            metrics = analysis.get("metrics", {})
            
            # Step 3: Generate optimizations
            optimizations = self.generate_optimizations(iteration, analysis)
            
            # Step 4: Apply optimizations
            applied = self.apply_optimizations(iteration, optimizations)
            
            # Step 5: Save checkpoint
            iter_dir = self.save_checkpoint(iteration)
            
            # Record history
            self.history.append({
                "iteration": iteration,
                "metrics": metrics,
                "optimizations_count": len(optimizations),
                "optimizations_applied": applied,
                "timestamp": datetime.now().isoformat(),
            })
            
            # Step 6: Check continuation condition
            if not self.should_continue(iteration, metrics):
                print("\nLoop stopped", file=sys.stderr)
                break
            
            # Small delay between iterations
            time.sleep(2)
        
        # Final summary
        print(f"\n{'='*60}", file=sys.stderr)
        print("Reinforcement Learning Loop Completed", file=sys.stderr)
        print(f"{'='*60}", file=sys.stderr)
        print(f"Total iterations: {self.current_iteration}", file=sys.stderr)
        print(f"Best pass rate: {self.best_pass_rate:.3f} (iteration {self.best_iteration})", file=sys.stderr)
        
        # Save final history
        history_path = self.checkpoint_dir / "history.json"
        history_path.write_text(json.dumps({
            "total_iterations": self.current_iteration,
            "best_pass_rate": self.best_pass_rate,
            "best_iteration": self.best_iteration,
            "history": self.history,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Reinforcement learning loop for automated testing optimization"
    )
    ap.add_argument("--base-url", default=os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    ap.add_argument("--max-iterations", type=int, default=10, help="Maximum iterations")
    ap.add_argument("--improvement-threshold", type=float, default=0.03, help="Minimum improvement threshold")
    ap.add_argument("--checkpoint-dir", type=str, default="checkpoints", help="Checkpoint directory")
    ap.add_argument("--resume-from", type=str, help="Resume from specific iteration checkpoint")
    ap.add_argument("--no-auto-apply", action="store_true", help="Disable automatic optimization application")
    
    args = ap.parse_args()
    
    loop = ReinforcementLoop(
        base_url=args.base_url,
        max_iterations=args.max_iterations,
        improvement_threshold=args.improvement_threshold,
        checkpoint_dir=Path(args.checkpoint_dir),
        auto_apply=not args.no_auto_apply,
    )
    
    resume_path = Path(args.resume_from) if args.resume_from else None
    
    return loop.run(resume_path)


if __name__ == "__main__":
    sys.exit(main())
