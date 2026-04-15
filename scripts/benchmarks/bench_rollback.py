#!/usr/bin/env python3
"""
Rollback tool for reinforcement learning loop.
Supports rolling back to any previous checkpoint or file version.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List


class RollbackManager:
    """Manages rollback operations for checkpoints and file versions."""
    
    def __init__(self, checkpoint_dir: Path):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.backup_dir = Path("app/prompts/backups")
    
    def list_checkpoints(self) -> List[Dict[str, Any]]:
        """List all available checkpoints."""
        
        checkpoints = []
        
        if not self.checkpoint_dir.exists():
            return checkpoints
        
        for item in self.checkpoint_dir.iterdir():
            if item.is_dir() and item.name.startswith("iter_"):
                state_file = item / "state.json"
                if state_file.exists():
                    with open(state_file, "r", encoding="utf-8") as f:
                        state = json.load(f)
                    
                    checkpoints.append({
                        "iteration": state.get("iteration", int(item.name.replace("iter_", ""))),
                        "path": str(item),
                        "timestamp": state.get("timestamp", ""),
                        "best_pass_rate": state.get("best_pass_rate", 0.0),
                    })
        
        return sorted(checkpoints, key=lambda x: x["iteration"])
    
    def rollback_to_checkpoint(self, iteration: int) -> bool:
        """Rollback the entire system to a specific checkpoint iteration."""
        
        checkpoint_path = self.checkpoint_dir / f"iter_{iteration}"
        if not checkpoint_path.exists():
            print(f"Checkpoint not found: {checkpoint_path}", file=sys.stderr)
            return False
        
        print(f"Rolling back to iteration {iteration}...", file=sys.stderr)
        
        # Load modifications log
        modifications_file = checkpoint_path / "modifications.json"
        if not modifications_file.exists():
            print("No modifications to rollback", file=sys.stderr)
            return True
        
        with open(modifications_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        modifications = data.get("modifications", [])
        
        # Rollback in reverse order (LIFO)
        for mod in reversed(modifications):
            backup_path = Path(mod.get("backup_path", ""))
            target_file = Path(mod.get("target_file", ""))
            
            if backup_path.exists() and target_file.exists():
                try:
                    shutil.copy2(backup_path, target_file)
                    print(f"Restored: {target_file}", file=sys.stderr)
                except Exception as e:
                    print(f"Failed to restore {target_file}: {e}", file=sys.stderr)
                    return False
        
        print(f"Successfully rolled back to iteration {iteration}", file=sys.stderr)
        return True
    
    def list_backup_versions(self, target_file: Path) -> List[Dict[str, Any]]:
        """List all backup versions for a specific file."""
        
        backups = []
        
        if not self.backup_dir.exists():
            return backups
        
        target_name = target_file.name
        pattern = f"{target_name}.v*"
        
        for backup_file in self.backup_dir.glob(pattern):
            stat = backup_file.stat()
            backups.append({
                "path": str(backup_file),
                "timestamp": stat.st_mtime,
                "size": stat.st_size,
            })
        
        return sorted(backups, key=lambda x: x["timestamp"], reverse=True)
    
    def restore_file_version(self, target_file: Path, backup_path: Path) -> bool:
        """Restore a specific file from backup."""
        
        if not backup_path.exists():
            print(f"Backup not found: {backup_path}", file=sys.stderr)
            return False
        
        if not target_file.exists():
            print(f"Target file not found: {target_file}", file=sys.stderr)
            return False
        
        try:
            shutil.copy2(backup_path, target_file)
            print(f"Restored {target_file} from {backup_path}", file=sys.stderr)
            return True
        except Exception as e:
            print(f"Failed to restore: {e}", file=sys.stderr)
            return False
    
    def show_checkpoint_diff(self, iteration: int) -> bool:
        """Show the differences between current state and a checkpoint."""
        
        checkpoint_path = self.checkpoint_dir / f"iter_{iteration}"
        if not checkpoint_path.exists():
            print(f"Checkpoint not found: {checkpoint_path}", file=sys.stderr)
            return False
        
        # Load test report
        test_report = checkpoint_path / "test_report.json"
        if test_report.exists():
            print(f"\n=== Test Report for Iteration {iteration} ===", file=sys.stderr)
            with open(test_report, "r", encoding="utf-8") as f:
                report = json.load(f)
            
            print(f"Overall pass rate: {report.get('http_200_ops', 0) / report.get('total_crud_ops', 1) * 100:.1f}%", file=sys.stderr)
            print(f"Recall pass rate: {report.get('recall_passed', 0) / report.get('recall_total', 1) * 100:.1f}%", file=sys.stderr)
        
        # Load analysis
        analysis = checkpoint_path / "analysis.json"
        if analysis.exists():
            print(f"\n=== Analysis for Iteration {iteration} ===", file=sys.stderr)
            with open(analysis, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            metrics = data.get("metrics", {})
            print(f"Overall pass rate: {metrics.get('overall_pass_rate', 0) * 100:.1f}%", file=sys.stderr)
            print(f"CRUD pass rate: {metrics.get('crud_pass_rate', 0) * 100:.1f}%", file=sys.stderr)
            print(f"Recall pass rate: {metrics.get('recall_pass_rate', 0) * 100:.1f}%", file=sys.stderr)
            
            failures = data.get("failures", {})
            print(f"\nTotal failures: {failures.get('total_failures', 0)}", file=sys.stderr)
            print(f"By type: {failures.get('by_type', {})}", file=sys.stderr)
            print(f"By layer: {failures.get('by_layer', {})}", file=sys.stderr)
        
        # Load optimizations
        optimizations = checkpoint_path / "optimizations.json"
        if optimizations.exists():
            print(f"\n=== Optimizations for Iteration {iteration} ===", file=sys.stderr)
            with open(optimizations, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            opts = data.get("optimizations", [])
            print(f"Total optimizations: {len(opts)}", file=sys.stderr)
            for i, opt in enumerate(opts):
                print(f"  {i+1}. {opt.get('target_file')} ({opt.get('modification')}) - {opt.get('priority')}", file=sys.stderr)
        
        return True


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Rollback tool for reinforcement learning loop"
    )
    ap.add_argument("--checkpoint-dir", type=str, default="checkpoints", help="Checkpoint directory")
    
    subparsers = ap.add_subparsers(dest="command", help="Available commands")
    
    # List checkpoints
    subparsers.add_parser("list", help="List all checkpoints")
    
    # Rollback to checkpoint
    rollback_parser = subparsers.add_parser("rollback", help="Rollback to specific checkpoint")
    rollback_parser.add_argument("iteration", type=int, help="Iteration number to rollback to")
    
    # Show checkpoint diff
    diff_parser = subparsers.add_parser("diff", help="Show checkpoint differences")
    diff_parser.add_argument("iteration", type=int, help="Iteration number to compare")
    
    # List backup versions
    backup_parser = subparsers.add_parser("backups", help="List backup versions for a file")
    backup_parser.add_argument("file", type=str, help="File to list backups for")
    
    # Restore file version
    restore_parser = subparsers.add_parser("restore", help="Restore file from backup")
    restore_parser.add_argument("target_file", type=str, help="Target file to restore")
    restore_parser.add_argument("backup_file", type=str, help="Backup file to restore from")
    
    args = ap.parse_args()
    
    if not args.command:
        ap.print_help()
        return 1
    
    manager = RollbackManager(Path(args.checkpoint_dir))
    
    if args.command == "list":
        checkpoints = manager.list_checkpoints()
        
        if not checkpoints:
            print("No checkpoints found", file=sys.stderr)
            return 0
        
        print("Available checkpoints:", file=sys.stderr)
        for cp in checkpoints:
            print(f"  Iteration {cp['iteration']}: {cp['timestamp']} (pass rate: {cp['best_pass_rate']:.3f})", file=sys.stderr)
        
        return 0
    
    elif args.command == "rollback":
        success = manager.rollback_to_checkpoint(args.iteration)
        return 0 if success else 1
    
    elif args.command == "diff":
        success = manager.show_checkpoint_diff(args.iteration)
        return 0 if success else 1
    
    elif args.command == "backups":
        target_file = Path(args.file)
        backups = manager.list_backup_versions(target_file)
        
        if not backups:
            print(f"No backups found for {target_file}", file=sys.stderr)
            return 0
        
        print(f"Backup versions for {target_file}:", file=sys.stderr)
        for i, backup in enumerate(backups):
            from datetime import datetime
            ts = datetime.fromtimestamp(backup['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
            print(f"  {i+1}. {backup['path']} ({ts}, {backup['size']} bytes)", file=sys.stderr)
        
        return 0
    
    elif args.command == "restore":
        target_file = Path(args.target_file)
        backup_file = Path(args.backup_file)
        
        success = manager.restore_file_version(target_file, backup_file)
        return 0 if success else 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
