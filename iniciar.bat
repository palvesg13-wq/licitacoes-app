@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Licitacoes - Intermediacao

where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (
  where python >nul 2>nul
  if %errorlevel%==0 (set PY=python) else (
    echo Python nao encontrado. Instalando pelo winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo.
    echo Feche esta janela e abra o iniciar.bat de novo.
    pause
    exit /b
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente pela primeira vez, aguarde...
  %PY% -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
)

echo Abrindo o app no navegador. Deixe esta janela aberta enquanto usa.
".venv\Scripts\python.exe" -m streamlit run app.py --server.headless false --browser.gatherUsageStats false
pause
