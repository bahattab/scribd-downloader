@echo off
setlocal
set "FSD_EXE="
echo Select the installed FreeScribdDownloader.exe by pasting its full path.
set /p "FSD_EXE=Path: "
set "FSD_EXE=%FSD_EXE:"=%"
if not exist "%FSD_EXE%" (
  echo Installed EXE not found.
  exit /b 1
)
set "FSD_QA_DIR=%TEMP%\FSD-Independent-QA-%RANDOM%-%RANDOM%"
start "" "%FSD_EXE%" --data-dir "%FSD_QA_DIR%"
endlocal
