@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "FORCE_ARG="
if /i "%~1"=="--force" set "FORCE_ARG=--force"
if defined FORCE_ARG (
  title 备用刷新 - 强制重启仿真
) else (
title 备用刷新 - 一键修复服务
)

if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined SSH_USER set "SSH_USER=ubuntu"
set "SSH_TARGET="

echo ============================================
echo   巡检机器人 服务体检与一键修复
echo ============================================
echo.

ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new %SSH_USER%@%IP% "echo ok" >nul 2>nul
if not errorlevel 1 set "SSH_TARGET=%SSH_USER%@%IP%"
if defined SSH_TARGET goto :connected

ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new %SSH_USER%@%HOST% "echo ok" >nul 2>nul
if not errorlevel 1 set "SSH_TARGET=%SSH_USER%@%HOST%"
if defined SSH_TARGET goto :connected

echo [错误] 无法通过 SSH 连接服务器（%IP% / %HOST%）。
echo        请确认虚拟机已开机，并与主机处于同一网络。
echo        也可以运行「备用刷新-运行诊断.bat」查看连接情况。
echo.
pause
exit /b 1

:connected
echo [连接] 已连接 %SSH_TARGET%，开始检查服务…
echo.
ssh -o BatchMode=yes -o ConnectTimeout=8 %SSH_TARGET% "bash ~/patrol_robot/scripts/repair_services.sh %FORCE_ARG%"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" goto :failed

set "BASE="
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:8080/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%IP%:8080"
if defined BASE goto :open
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:8080/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%HOST%:8080"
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

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请在本目录创建该文件并配置 IP、HOST、SSH_USER 后再运行。
echo.
pause
exit /b 1
