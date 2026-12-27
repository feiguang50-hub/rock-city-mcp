@echo off
setlocal
if exist "%~dp0runtime\python.exe" goto portable
py -3.13 "%~dp0bootstrap.py" %*
exit /b %errorlevel%

:portable
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\configure.py" || exit /b 1
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\doctor.py"
exit /b %errorlevel%
