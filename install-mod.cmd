@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0mod\deploy.ps1"
exit /b %errorlevel%
