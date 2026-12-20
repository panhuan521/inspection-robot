@echo off
chcp 65001 >nul
setlocal EnableExtensions
title 备用刷新 - 运行诊断
if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined CONSOLE_PORT set "CONSOLE_PORT=8080"

echo ============================================
echo   巡检机器人 运行诊断
echo ============================================
echo.
echo [1/3] 本机到服务器入口检测
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if errorlevel 1 echo   主入口   %IP%:%CONSOLE_PORT%    无法访问
if not errorlevel 1 echo   主入口   %IP%:%CONSOLE_PORT%    正常
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:%CONSOLE_PORT%/api/state" >nul 2>nul
if errorlevel 1 echo   备用入口 %HOST%:%CONSOLE_PORT%    无法访问
if not errorlevel 1 echo   备用入口 %HOST%:%CONSOLE_PORT%    正常
echo.

set "PY_CMD="
python -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
if not errorlevel 1 set "PY_CMD=python"
if not defined PY_CMD (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
  if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD goto :no_python

echo [2/3] 服务器端详细诊断
echo.
%PY_CMD% "%~dp0scripts\server_ssh.py" diagnose
if errorlevel 1 goto :ssh_failed
echo.
echo [3/3] 诊断完成
pause
exit /b 0

:ssh_failed
echo.
echo [提示] SSH 诊断未能完成。
echo        请确认服务器已开机，并在「服务器连接配置.bat」中检查地址、端口、用户名和密码。
echo.
pause
exit /b 1

:no_python
echo [错误] 未检测到 Python 3，无法使用已保存的密码执行远程诊断。
echo        请安装 Python 3，或在终端中手动执行 SSH 命令。
echo.
pause
exit /b 1

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请先运行「服务器连接配置.bat」创建配置。
echo.
pause
exit /b 1
