@echo off
REM Run BIOINTELLIGENCE from source, without building. Useful for checking a
REM change before packaging.
setlocal
python -m pip install -r requirements.txt >nul 2>&1
python -m biointel
