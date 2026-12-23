@echo off
rem Double-click to run Nuqta. The first start installs what it needs and takes a few minutes.
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>nul
if errorlevel 1 (
  echo Nuqta needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist ".venv\ready" (
  echo Setting up Nuqta for the first time...
  %PY% -m venv .venv || goto failed
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto failed
  ".venv\Scripts\python.exe" -m pip install -e . || goto failed
  echo done> ".venv\ready"
)
".venv\Scripts\python.exe" -m nuqta %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Something went wrong. The lines above say what.
pause
exit /b 1
