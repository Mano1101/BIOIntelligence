@echo off
REM Builds the three edition installers with NSIS. They are the same
REM application: the edition only decides which data profile the installer
REM offers to download after it finishes, so there is one source tree and
REM three installers, not three builds of the program.
REM
REM Needs: NSIS 3 (makensis.exe on PATH).

setlocal
set HERE=%~dp0
set STAGE=%HERE%installer\src

echo Staging the source into %STAGE%
if exist "%STAGE%" rmdir /s /q "%STAGE%"
mkdir "%STAGE%"
robocopy "%HERE%." "%STAGE%" /E /XD "%STAGE%" .git __pycache__ build dist dist_installer .pytest_cache /XF *.pyc >nul
if %ERRORLEVEL% GEQ 8 (
  echo Staging failed.
  exit /b 1
)

for %%E in (Essential Research Complete) do (
  echo Building the %%E installer...
  makensis /DEDITION=%%E "%HERE%installer\BIOINTELLIGENCE.nsi"
  if errorlevel 1 (
    echo %%E installer failed.
    exit /b 1
  )
)

echo Done. The three installers are beside BIOINTELLIGENCE.nsi in installer\.
endlocal
