@echo off
rem HB Outbox: stop the watcher and remove it (and its saved token) from this PC.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Setup-HB-Outbox.ps1" -Uninstall
echo.
pause
