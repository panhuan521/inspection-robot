@echo off
chcp 65001 >nul
setlocal EnableExtensions
title 备用刷新 - 开始巡检
if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
set "BASE="

curl.exe -fsS -4 -m 3 -o nul "http://%IP%:8080/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%IP%:8080"
if defined BASE goto :send
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:8080/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%HOST%:8080"
if defined BASE goto :send

echo [提示] 服务无响应，请先运行「备用刷新-一键修复服务.bat」。
echo.
pause
exit /b 1

:send
curl.exe -fsS -4 -m 4 -X POST "%BASE%/api/mission/start" >nul 2>nul
if errorlevel 1 echo [提示] 开始巡检指令发送失败，请检查服务状态。
if not errorlevel 1 echo [完成] 已发送「开始巡检」指令。
echo        若任务正在运行，该指令会被自动忽略，不会中断当前巡检。
start "" "%BASE%/?r=%RANDOM%%RANDOM%"
exit /b 0

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请在本目录创建该文件并配置 IP、HOST 后再运行。
echo.
pause
exit /b 1
