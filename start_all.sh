#!/bin/bash
# v0.0.3 完整启动脚本 (Linux/Mac)

echo "========================================"
echo "Multi-Agent Memory Service v0.0.3"
echo "完整启动 (后端 + 前端)"
echo "========================================"
echo ""

# 检查端口占用
echo "[检查] 检查端口占用..."
if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null ; then
    echo "[警告] 端口 8000 已被占用"
    exit 1
fi

# 启动后端
echo ""
echo "[1/3] 启动后端服务..."
echo ""
python -m memory_service.main &
BACKEND_PID=$!
echo "后端 PID: $BACKEND_PID"

# 等待后端启动
echo ""
echo "[等待] 等待后端服务启动 (10秒)..."
sleep 10

# 检查后端是否启动成功
echo ""
echo "[检查] 检查后端服务状态..."
if curl -s http://localhost:8000/health >/dev/null ; then
    echo "[成功] 后端服务启动成功！"
else
    echo "[警告] 后端服务可能未启动"
fi

# 启动管理后台
echo ""
echo "[2/3] 启动管理后台..."
echo ""
if [ -d "frontend-admin" ]; then
    cd frontend-admin
    npm install >/dev/null 2>&1
    npm run dev >/dev/null 2>&1 &
    ADMIN_PID=$!
    cd ..
    echo "管理后台 PID: $ADMIN_PID"
else
    echo "[错误] frontend-admin 目录不存在"
fi

# 启动用户前端
echo ""
echo "[3/3] 启动用户前端..."
echo ""
if [ -d "frontend-user" ]; then
    cd frontend-user
    npm install >/dev/null 2>&1
    npm run dev >/dev/null 2>&1 &
    USER_PID=$!
    cd ..
    echo "用户前端 PID: $USER_PID"
else
    echo "[错误] frontend-user 目录不存在"
fi

# 等待前端启动
echo ""
echo "[等待] 等待前端服务启动 (15秒)..."
sleep 15

# 显示访问信息
echo ""
echo "========================================"
echo "启动完成！"
echo "========================================"
echo ""
echo "访问地址:"
echo "  - 后端 API:      http://localhost:8000"
echo "  - API 文档:      http://localhost:8000/docs"
echo "  - 健康检查:      http://localhost:8000/health"
echo ""
echo "  - 管理后台:      http://localhost:5173"
echo "  - 用户前端:      http://localhost:5174"
echo ""
echo "按 Ctrl+C 停止所有服务"
echo ""

# 等待用户中断
trap "kill $BACKEND_PID $ADMIN_PID $USER_PID 2>/dev/null; exit" INT TERM
wait
