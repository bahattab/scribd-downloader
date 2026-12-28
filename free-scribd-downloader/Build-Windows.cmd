@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe call Setup-Windows.cmd
if not exist .venv\Scripts\python.exe exit /b 1
.venv\Scripts\python.exe -m pip install -r build\requirements.txt || exit /b 1
if not exist build\ocr-runtime\OCR-PROVENANCE.txt (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File build\prepare_ocr.ps1 || exit /b 1
)
if not exist build\office-runtime\OFFICE-FILES.json (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File build\prepare_office.ps1 -Python "%~dp0.venv\Scripts\python.exe" || exit /b 1
)
.venv\Scripts\python.exe build_release.py || exit /b 1
echo Build and frozen self-test completed. See release\.
