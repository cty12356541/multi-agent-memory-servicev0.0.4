@echo off
REM v0.0.3 完整启动脚本 - 后端 + 前端

echo ========================================
echo Multi-Agent Memory Service v0.0.3
echo 完整启动 (后端 + 前端)
echo ========================================
echo.

REM 检查端口占用
echo [检查] 检查端口占用...
netstat -ano | findstr ":8000" >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo [警告] 端口 8000 已被占用，请先关闭占用该端口的进程
    pause
    exit /b 1
)

REM 启动后端
echo.
echo [1/3] 启动后端服务...
echo.
start "Memory Service Backend" cmd /k "cd /d %CD% && python -m memory_service.main"

REM 等待后端启动
echo [等待] 等待后端服务启动 (10秒)...
timeout /t 10 /nobreak >nul

REM 检查后端是否启动成功
echo.
echo [检查] 检查后端服务状态...
curl -s http://localhost:8000/health >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo [成功] 后端服务启动成功！
) else (
    echo [警告] 后端服务可能未启动，请检查日志
)

REM 启动管理后台
echo.
echo [2/3] 启动管理后台...
echo.
if exist "frontend-admin" (
    start "Admin Dashboard" cmd /k "cd /d %CD%\frontend-admin && echo 正在安装依赖... && npm install && echo. && echo 启动开发服务器... && npm run dev"
) else (
    echo [错误] frontend-admin 目录不存在
)

REM 启动用户前端
echo.
echo [3/3] 启动用户前端...
echo.
if exist "frontend-user" (
    start "User Frontend" cmd /k "cd /d %CD%\frontend-user && echo 正在安装依赖... && npm install && echo. && echo 启动开发服务器... && npm run dev"
) else (
    echo [错误] frontend-user 目录不存在
)

REM 等待前端启动
echo.
echo [等待] 等待前端服务启动 (15秒)...
timeout /t 15 /nobreak >nul

REM 显示访问信息
echo.
echo ========================================
echo 启动完成！
echo ========================================
echo.
echo 访问地址:
echo   - 后端 API:      http://localhost:8000
echo   - API 文档:      http://localhost:8000/docs
echo   - 健康检查:      http://localhost:8000/health
echo.
echo   - 管理后台:      http://localhost:5173
echo   - 用户前端:      http://localhost:5174
echo.
echo 按任意键关闭此窗口（服务将继续运行）...
pause >nul
