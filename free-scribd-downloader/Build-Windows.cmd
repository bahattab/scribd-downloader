@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe call Setup-Windows.cmd
if not exist .venv\Scripts\python.exe exit /b 1
.venv\Scripts\python.exe -m pip install -r build\requirements.txt || exit /b 1
.venv\Scripts\python.exe build_release.py || exit /b 1
echo Build and frozen self-test completed. See release\.
