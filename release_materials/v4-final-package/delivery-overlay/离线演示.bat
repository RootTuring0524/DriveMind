@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0delivery\start.ps1" -Mode dev %*
set RC=%ERRORLEVEL%
if not "%RC%"=="0" pause
exit /b %RC%
