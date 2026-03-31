@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "ROOT=%~dp0"

set "PYEXE="
if exist "%ROOT%.venv\Scripts\python.exe" set "PYEXE=%ROOT%.venv\Scripts\python.exe"
if not defined PYEXE if exist "%ROOT%venv\Scripts\python.exe" set "PYEXE=%ROOT%venv\Scripts\python.exe"

if not defined PYEXE (
  echo Nao encontrei .venv\Scripts\python.exe
  echo Crie o ambiente primeiro:
  echo   py -m venv .venv
  pause
  exit /b 1
)

echo Instalando dependencias com:
echo   !PYEXE! -m pip install -r requirements.txt
echo.
"!PYEXE!" -m pip install -U pip
"!PYEXE!" -m pip install -r "%ROOT%requirements.txt"
if errorlevel 1 (
  echo.
  echo Falha no pip. Tente manualmente no PowerShell:
  echo   . .\.venv\Scripts\Activate.ps1
  echo   pip install -r requirements.txt
  pause
  exit /b 1
)

echo.
echo playwright install chromium
"!PYEXE!" -m playwright install chromium

echo.
echo Pronto. Agora use abrir_automation_hub.bat
pause
exit /b 0
