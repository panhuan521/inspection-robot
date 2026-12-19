@echo off
chcp 65001 >nul
setlocal EnableExtensions
title 备用刷新 - 运行诊断
if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined SSH_USER set "SSH_USER=ubuntu"

echo ============================================
echo   巡检机器人 运行诊断
echo ============================================
echo.
echo [1/3] 本机到服务器入口检测
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:8080/api/state" >nul 2>nul
if errorlevel 1 echo   主入口   %IP%:8080    无法访问
if not errorlevel 1 echo   主入口   %IP%:8080    正常
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:8080/api/state" >nul 2>nul
if errorlevel 1 echo   备用入口 %HOST%:8080    无法访问
if not errorlevel 1 echo   备用入口 %HOST%:8080    正常
echo.

set "SSH_TARGET="
ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new %SSH_USER%@%IP% "echo ok" >nul 2>nul
if not errorlevel 1 set "SSH_TARGET=%SSH_USER%@%IP%"
if defined SSH_TARGET goto :ssh_ok
ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new %SSH_USER%@%HOST% "echo ok" >nul 2>nul
if not errorlevel 1 set "SSH_TARGET=%SSH_USER%@%HOST%"
if defined SSH_TARGET goto :ssh_ok

echo [2/3] SSH 不可达，跳过服务器端诊断。
echo       请确认虚拟机已开机，或运行「备用刷新-一键修复服务.bat」。
echo.
pause
exit /b 1

:ssh_ok
echo [2/3] 服务器端详细诊断
echo.
ssh -o BatchMode=yes -o ConnectTimeout=8 %SSH_TARGET% "bash ~/patrol_robot/scripts/diagnose_patrol.sh"
echo.
echo [3/3] 诊断完成
pause
exit /b 0

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请在本目录创建该文件并配置 IP、HOST、SSH_USER 后再运行。
echo.
pause
exit /b 1
