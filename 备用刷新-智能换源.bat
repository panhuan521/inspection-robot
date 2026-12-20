@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "VIEW=%~1"
if defined VIEW (
  set "TITLE=备用刷新 - 全屏 %VIEW%"
  set "HASH=#fs=%VIEW%"
) else (
  set "TITLE=备用刷新 - 智能换源"
  set "HASH="
)
title %TITLE%

if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined CONSOLE_PORT set "CONSOLE_PORT=8080"
set "BASE="

curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%IP%:%CONSOLE_PORT%"
if defined BASE goto :open

curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%HOST%:%CONSOLE_PORT%"
if defined BASE goto :open

echo.
echo [提示] 主入口 %IP% 与备用入口 %HOST% 均无响应。
echo        请先运行本目录下的「备用刷新-一键修复服务.bat」恢复服务。
echo        若仍无法访问，请运行「备用刷新-运行诊断.bat」查看原因。
echo.
pause
exit /b 1

:open
echo [入口] %BASE%  %HASH%
start "" "%BASE%/?r=%RANDOM%%RANDOM%%HASH%"
exit /b 0

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请先运行「服务器连接配置.bat」创建配置。
echo.
pause
exit /b 1
