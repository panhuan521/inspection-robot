@echo off
chcp 65001 >nul
title 巡检机器人 - 服务器连接配置
cd /d "%~dp0"

set "PY_CMD="
python -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
if not errorlevel 1 set "PY_CMD=python"
if not defined PY_CMD (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
  if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD goto :no_python

%PY_CMD% "%~dp0scripts\connection_manager.py" --open
if errorlevel 1 pause
exit /b %errorlevel%

:no_python
echo [错误] 未检测到 Python 3，请先安装 Python 并加入 PATH。
echo        安装完成后重新双击本文件即可。
echo.
pause
exit /b 1
