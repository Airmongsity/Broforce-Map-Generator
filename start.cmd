@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 -m brogen %*
) else if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -B -X utf8 -m brogen %*
) else (
  py -3.13 -B -X utf8 -m brogen %*
)
if errorlevel 1 (
  echo See README.md for Python and dependency setup.
  pause
  exit /b 1
)
