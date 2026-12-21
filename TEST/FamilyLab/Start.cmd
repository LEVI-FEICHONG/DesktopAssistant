@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -B server.py
goto end
:python
python -B server.py
:end
pause
