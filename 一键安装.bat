@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===============================================================
echo   Antigravity Update Notifier - One-Click Installer (Windows)
echo ===============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
