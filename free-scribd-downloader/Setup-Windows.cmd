@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1 && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 (
  echo Please install Python 3.10 or newer from https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
%PY% -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo Setup complete. Run Start-Windows.cmd.
pause
exit /b 0
:fail
echo Setup failed. See the messages above.
pause
exit /b 1
