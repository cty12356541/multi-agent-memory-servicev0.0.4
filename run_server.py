#!/usr/bin/env python
"""服务启动器 - 简化版本"""

import sys
import os

# 设置路径
project_root = r"D:\公司项目\multi-agent-memory-servicev0.0.3"
src_path = os.path.join(project_root, "src")

if src_path not in sys.path:
    sys.path.insert(0, src_path)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

os.chdir(project_root)

# 直接从模块导入并运行
from memory_service.main import app
import uvicorn

if __name__ == "__main__":
    print("=" * 50)
    print("Memory Service v0.0.3")
    print("=" * 50)
    
    # 使用 app 直接启动
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8006,
        log_level="info",
    )