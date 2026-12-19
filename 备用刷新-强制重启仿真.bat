@echo off
chcp 65001 >nul
call "%~dp0备用刷新-一键修复服务.bat" --force
exit /b %errorlevel%
