@echo off
chcp 65001 >nul
setlocal EnableExtensions
title 备用刷新 - 启动服务器
if not exist "%~dp0本地私有配置.bat" goto :no_config
call "%~dp0本地私有配置.bat"
if not defined IP goto :no_config
if not defined HOST set "HOST=%IP%"
if not defined CONSOLE_PORT set "CONSOLE_PORT=8080"
set "BASE="

curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 set "BASE=http://%IP%:%CONSOLE_PORT%"
if defined BASE goto :open

echo [检测] 服务暂未响应，检查虚拟机状态…
if not defined VMRUN goto :manual
if not defined VMX goto :manual
if not defined VMX_NAME for %%F in ("%VMX%") do set "VMX_NAME=%%~nxF"
if not defined VMX_NAME goto :manual
if not exist "%VMRUN%" goto :manual
if not exist "%VMX%" goto :manual

"%VMRUN%" list 2>nul | findstr /i /c:"%VMX_NAME%" >nul 2>nul
if not errorlevel 1 goto :wait_boot

echo [启动] 正在启动虚拟机（无界面模式）…
"%VMRUN%" start "%VMX%" nogui >nul 2>nul
if errorlevel 1 goto :vmwarn
goto :wait_boot

:vmwarn
echo [警告] vmrun 启动返回异常，可能虚拟机已处于运行或挂起状态。

:wait_boot
echo [等待] 正在等待服务器与巡检服务启动（约 60~90 秒）…
set "N=0"
:wait_loop
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 goto :ready
curl.exe -fsS -4 -m 3 -o nul "http://%HOST%:%CONSOLE_PORT%/api/state" >nul 2>nul
if not errorlevel 1 goto :ready
set /a N+=1
if %N% GEQ 40 goto :timeout
ping -n 4 127.0.0.1 >nul
goto :wait_loop

:ready
set "BASE=http://%IP%:%CONSOLE_PORT%"
curl.exe -fsS -4 -m 3 -o nul "http://%IP%:%CONSOLE_PORT%/api/state" >nul 2>nul
if errorlevel 1 set "BASE=http://%HOST%:%CONSOLE_PORT%"
echo [完成] 服务器已就绪。
goto :open

:manual
echo [提示] 未找到 VMware 启动程序或虚拟机文件，请手动开启虚拟机。
echo        VMRUN: %VMRUN%
echo        VMX  : %VMX%
echo.
pause
exit /b 1

:timeout
echo [提示] 已等待约 120 秒仍未检测到监控接口。
echo        若虚拟机已开机，请运行「备用刷新-一键修复服务.bat」。
echo.
pause
exit /b 1

:open
start "" "%BASE%/?r=%RANDOM%%RANDOM%"
exit /b 0

:no_config
echo [提示] 未找到本地私有配置「本地私有配置.bat」，或配置缺少服务器地址。
echo        请先运行「服务器连接配置.bat」创建配置，再填写本机 VMware 选项。
echo.
pause
exit /b 1
