@echo off
setlocal
if exist "%~dp0runtime\python.exe" goto portable
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 goto py313
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 goto py312
py -3 "%~dp0bootstrap.py" %*
exit /b %errorlevel%

:py313
py -3.13 "%~dp0bootstrap.py" %*
exit /b %errorlevel%

:py312
py -3.12 "%~dp0bootstrap.py" %*
exit /b %errorlevel%

:portable
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\configure.py" || exit /b 1
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0app\doctor.py"
exit /b %errorlevel%
