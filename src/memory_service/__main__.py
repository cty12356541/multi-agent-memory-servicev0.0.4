"""
支持 python -m memory_service 运行

Usage:
    python -m memory_service
    python -m memory_service --host 0.0.0.0 --port 8000
"""

import argparse
import uvicorn
from .main import create_app
from .core.config import get_config


def main():
    parser = argparse.ArgumentParser(description="Multi-Agent Memory Service")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    parser.add_argument("--log-level", default="info", help="Log level")
    
    args = parser.parse_args()
    
    config = get_config()
    
    uvicorn.run(
        "memory_service.main:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
        reload=args.reload or (config.env == "development"),
    )


if __name__ == "__main__":
    main()
