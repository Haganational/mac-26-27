@echo off
rem HB Outbox: one-time setup. Asks for a GitHub token, makes the "HB Outbox" folder on the Desktop, starts the watcher.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Setup-HB-Outbox.ps1"
echo.
pause
