@echo off
chcp 65001 >nul
title 备用刷新 - 备用入口
if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined HOST goto :no_config
if not defined CONSOLE_PORT set "CONSOLE_PORT=8080"
start "" "http://%HOST%:%CONSOLE_PORT%/?r=%RANDOM%%RANDOM%"
exit /b 0

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或未配置 HOST。
echo        请先运行「服务器连接配置.bat」创建配置。
echo.
pause
exit /b 1
