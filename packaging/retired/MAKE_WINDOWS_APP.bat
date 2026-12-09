@echo off
REM One click: test, build, package, and keep a log the user can send.
REM Double-clicked from Explorer the window closes the moment this ends, so
REM every exit path pauses and everything is written to build_log.txt.
setlocal

set "LOG=build_log.txt"
echo BIOINTELLIGENCE build log > "%LOG%"
echo %DATE% %TIME% >> "%LOG%"

echo.
echo ================================================================
echo  BIOINTELLIGENCE - make a Windows application
echo ================================================================
echo.
echo Everything is also written to %LOG%.
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found on PATH.
    echo Install Python 3.11 or newer, ticking "Add python.exe to PATH".
    echo Python was not found on PATH. >> "%LOG%"
    pause
    exit /b 1
)

echo [1/3] Installing requirements...
python -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
    echo Installing the requirements failed. See %LOG%.
    pause
    exit /b 1
)

echo [2/3] Building the application...
call build_windows.bat >> "%LOG%" 2>&1
if errorlevel 1 (
    echo The build failed. See %LOG%.
    pause
    exit /b 1
)

echo [3/3] Building the installer...
call build_installer.bat >> "%LOG%" 2>&1
if errorlevel 1 (
    echo The application was built, but the installer step failed.
    echo See %LOG%. dist\BIOINTELLIGENCE still holds a working build.
    pause
    exit /b 1
)

echo.
echo Done. The installer is in installer\Output.
echo The log is in %LOG%.
pause
endlocal
exit /b 0
