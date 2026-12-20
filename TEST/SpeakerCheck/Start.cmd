@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title DeskP4 - Audio
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PY=C:\Espressif\tools\python\v5.5.7\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import urllib.request as u; assert b'DeskP4-Audio' in u.urlopen('http://127.0.0.1:8766/',timeout=1).read()" 2>nul
if not errorlevel 1 (
  start "" "http://127.0.0.1:8766/"
  exit /b 0
)
if not exist "build\DeskSpk.bin" (
  echo 正在编译音频固件，请等待。
  powershell.exe -NoProfile -Command "if (-not $env:IDF_PATH) { . 'C:\Espressif\tools\Microsoft.v5.5.7.PowerShell_profile.ps1' }; & '.\build.ps1'"
  if errorlevel 1 goto failed
)
echo 请在网页中操作。恢复校验完成前请勿关闭此窗口或拔下 USB。
"%PY%" -B -u audio_web.py
if not errorlevel 1 exit /b 0
:failed
echo 请检查 ESP-IDF 5.5.7、本机端口 8766 与固件构建结果。
pause
exit /b 1
