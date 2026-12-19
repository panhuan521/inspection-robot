@echo off
chcp 65001 >nul
call "%~dp0备用刷新-智能换源.bat" therCard
exit /b %errorlevel%
