@echo off
setlocal
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\configure.py" || exit /b 1
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\doctor.py"
exit /b %errorlevel%
