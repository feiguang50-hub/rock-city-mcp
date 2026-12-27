@echo off
setlocal
set "python=%~dp0runtime\python.exe"
if not exist "%python%" set "python=%~dp0.venv\Scripts\python.exe"
if not exist "%python%" (
    echo No Python environment found. Run setup.cmd first. 1>&2
    exit /b 1
)
if /I "%~1"=="--city" goto city
"%python%" -B -X utf8 "%~dp0check.py"
exit /b %errorlevel%

:city
"%python%" -B -X utf8 "%~dp0app\doctor.py" %*
exit /b %errorlevel%
