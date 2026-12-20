@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "FORCE_ARG="
if /i "%~1"=="--force" (
  set "FORCE_ARG=--force"
  title 备用刷新 - 强制重启仿真
) else (
  title 备用刷新 - 一键修复服务
)

if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined CONSOLE_PORT set "CONSOLE_PORT=8080"

echo ============================================
echo   巡检机器人 服务体检与一键修复
echo ============================================
echo.

set "PY_CMD="
python -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
if not errorlevel 1 set "PY_CMD=python"
if not defined PY_CMD (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
  if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD goto :no_python

if defined FORCE_ARG goto :repair_force
%PY_CMD% "%~dp0scripts\server_ssh.py" repair
set "RC=%ERRORLEVEL%"
goto :after_repair

:repair_force
%PY_CMD% "%~dp0scripts\server_ssh.py" repair --force
set "RC=%ERRORLEVEL%"

:after_repair
echo.
if not "%RC%"=="0" goto :failed

set "BASE="
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%IP%:%CONSOLE_PORT%"
if defined BASE goto :open
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%HOST%:%CONSOLE_PORT%"
if defined BASE goto :open

echo [提示] 服务已尝试修复，但网页入口尚未响应。
echo        请稍等 10 秒后运行「备用刷新-智能换源.bat」。
echo.
pause
exit /b 1

:open
start "" "%BASE%/?r=%RANDOM%%RANDOM%"
exit /b 0

:failed
echo [提示] 修复脚本返回异常（代码 %RC%）。
echo        请运行「备用刷新-运行诊断.bat」查看详细信息。
echo.
pause
exit /b %RC%

:no_python
echo [错误] 未检测到 Python 3，无法使用已保存的密码执行远程修复。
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
