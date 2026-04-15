@echo off
cd /d D:\公司项目\multi-agent-memory-servicev0.0.3
set PYTHONPATH=src
python -m uvicorn memory_service.main:app --host 127.0.0.1 --port 8003 --reload