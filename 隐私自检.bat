@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
python scripts\privacy_guard.py --all
if errorlevel 1 (
  echo.
  echo [结果] 发现隐私风险，请处理后再提交或上传。
) else (
  echo.
  echo [结果] 隐私检查通过。
)
pause
