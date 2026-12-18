@echo off
chcp 65001 >nul
title 巡检机器人 - 后端服务 (端口 8000)
cd /d "%~dp0backend"
echo ============================================
echo   巡检机器人 后端服务启动中...
echo   管理后台: http://localhost:8000/admin
echo   关闭本窗口即停止服务
echo ============================================
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
