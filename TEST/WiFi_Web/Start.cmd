@echo off
setlocal
chcp 65001 >nul
title DeskP4 - WiFi - TEST
cd /d "%~dp0"
if not exist "desk_web.py" goto missing
if not exist "index.html" goto missing
if not exist "device.py" goto missing
if not exist "firmware\main\main.c" goto missing
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "DESK_P4_RUNNER=%~dp0desk_web.py"
echo 正在启动本机联网控制台。测试和恢复期间请保留本窗口。
if defined IDF_PATH goto active
if exist "C:\Espressif\tools\Microsoft.v5.5.7.PowerShell_profile.ps1" goto profile
where eim.exe >nul 2>nul
if errorlevel 1 goto manual
eim.exe run "python desk_web.py" v5.5.7
if errorlevel 1 goto manual
goto finish
:profile
powershell.exe -NoLogo -NoProfile -Command ". 'C:\Espressif\tools\Microsoft.v5.5.7.PowerShell_profile.ps1'; if ($env:IDF_PATH) { python $env:DESK_P4_RUNNER; exit $LASTEXITCODE } else { exit 1 }"
if errorlevel 1 goto manual
goto finish
:active
python "%DESK_P4_RUNNER%"
if errorlevel 1 goto manual
goto finish
:missing
echo 请先把整个压缩包解压到本机文件夹，再双击 Start.cmd。
pause
exit /b 1
:manual
echo.
echo 若网页没有打开，请在桌面的 ESP-IDF 5.5.7 PowerShell 执行下面一行
echo python "%DESK_P4_RUNNER%"
pause
exit /b 1
:finish
endlocal
