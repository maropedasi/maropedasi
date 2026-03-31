@echo off
setlocal EnableDelayedExpansion
REM Automation Hub - interface grafica
REM IMPORTANTE: no Windows use "call py ..." ou python.exe completo do .venv
REM (senao o CMD encerra antes do Python terminar).

cd /d "%~dp0"
set "ROOT=%~dp0"
set "LOG=%ROOT%abrir_hub_ultimo.log"
title Automation Hub

echo [%date% %time%] === Inicio === > "%LOG%"
echo Pasta: %ROOT% >> "%LOG%"

set "PYEXE="
if exist "%ROOT%.venv\Scripts\python.exe" set "PYEXE=%ROOT%.venv\Scripts\python.exe"
if not defined PYEXE if exist "%ROOT%venv\Scripts\python.exe" set "PYEXE=%ROOT%venv\Scripts\python.exe"

if defined PYEXE (
  echo Usando: !PYEXE!
  echo Usando venv >> "%LOG%"
  "!PYEXE!" -c "import PySide6" 2>>"%LOG%"
  if errorlevel 1 (
    echo.
    echo [ERRO] PySide6 nao esta instalado NESTE ambiente (.venv).
    echo.
    echo Solucao rapida: de duplo clique em  instalar_dependencias.bat
    echo Ou no PowerShell na pasta do projeto:
    echo   . .\.venv\Scripts\Activate.ps1
    echo   pip install -r requirements.txt
    echo   python -m playwright install chromium
    echo.
    type "%LOG%"
    pause
    exit /b 1
  )
  echo.
  echo Iniciando... (pode minimizar esta janela)
  echo.
  REM Saida no proprio CMD para ver traceback; nao redirecionar para arquivo aqui
  "!PYEXE!" "%ROOT%main.py"
  set RC=!errorlevel!
) else (
  where py >nul 2>&1
  if !errorlevel! equ 0 (
    echo Sem pasta .venv — usando "py -3" (use "call" para nao encerrar o .bat cedo)
    call py -3 -c "import PySide6" 2>>"%LOG%"
    if errorlevel 1 (
      echo [ERRO] PySide6. Crie o venv: py -m venv .venv
      type "%LOG%"
      pause
      exit /b 1
    )
    echo.
    call py -3 "%ROOT%main.py"
    set RC=!errorlevel!
  ) else (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
      call python -c "import PySide6" 2>>"%LOG%"
      if errorlevel 1 (
        echo [ERRO] PySide6
        type "%LOG%"
        pause
        exit /b 1
      )
      call python "%ROOT%main.py"
      set RC=!errorlevel!
    ) else (
      echo [ERRO] Python nao encontrado.
      echo Crie: py -m venv .venv  depois  pip install -r requirements.txt
      pause
      exit /b 1
    )
  )
)

echo Codigo saida: !RC! >> "%LOG%"
echo.
echo ----- Encerrado (codigo !RC!) -----
echo Se nada abriu, copie as mensagens acima ou o arquivo: %LOG%
echo.
pause
endlocal
exit /b !RC!
