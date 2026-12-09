@echo off
REM Run BIOINTELLIGENCE from source, without building an application.
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Making the virtual environment and installing what is needed...
  python -m venv .venv || (pause & exit /b 1)
  .venv\Scripts\python.exe -m pip install --upgrade pip --quiet
  .venv\Scripts\python.exe -m pip install -r requirements.txt || (pause & exit /b 1)
)
.venv\Scripts\python.exe run_biointelligence.py %*
