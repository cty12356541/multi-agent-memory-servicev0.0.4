#!/usr/bin/env python3
"""Quick status check for reinforcement learning loop."""
import json
import sys
from pathlib import Path
from datetime import datetime


def check_status():
    """Check current status of all processes."""
    
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"🔍 强化学习优化循环状态检查", file=sys.stderr)
    print(f"{'='*60}\n", file=sys.stderr)
    
    # Check checkpoints
    checkpoint_dir = Path("checkpoints")
    if checkpoint_dir.exists():
        iterations = [d for d in checkpoint_dir.iterdir() if d.is_dir() and d.name.startswith("iter_")]
        if iterations:
            latest = max(iterations, key=lambda x: int(x.name.replace("iter_", "")))
            print(f"✅ 找到 {len(iterations)} 个迭代检查点", file=sys.stderr)
            print(f"📁 最新迭代: {latest.name}", file=sys.stderr)
            
            # Check for files in latest iteration
            files = list(latest.glob("*.json"))
            if files:
                print(f"📄 文件数量: {len(files)}", file=sys.stderr)
                for f in files:
                    print(f"  - {f.name}", file=sys.stderr)
            else:
                print("⚠️  检查点目录存在但无文件（测试可能仍在运行）", file=sys.stderr)
        else:
            print("⏳ 检查点目录存在但无迭代（初始化中）", file=sys.stderr)
    else:
        print("❌ 检查点目录不存在", file=sys.stderr)
    
    # Check for any recent report files
    reports_dir = Path("reports")
    if reports_dir.exists():
        recent_files = []
        for f in reports_dir.glob("iterative_*.json"):
            stat = f.stat()
            recent_files.append((f, stat.st_mtime))
        
        if recent_files:
            recent_files.sort(key=lambda x: x[1], reverse=True)
            latest_file, latest_time = recent_files[0]
            from datetime import datetime
            dt = datetime.fromtimestamp(latest_time)
            print(f"\n📊 最新报告文件: {latest_file.name}", file=sys.stderr)
            print(f"⏰ 生成时间: {dt.strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    
    print(f"\n{'='*60}\n", file=sys.stderr)


if __name__ == "__main__":
    check_status()
