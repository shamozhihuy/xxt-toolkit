@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python xxt_dedupe.py %*
if errorlevel 1 echo [exit code %errorlevel%]
if "%~1"=="" pause
endlocal
