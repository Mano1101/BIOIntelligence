@echo off
REM Build the application into a frozen Windows folder.
REM The suite runs first: a build that skips it can ship a known-broken
REM application, and the frozen build is the one people actually run.
setlocal

echo.
echo ================================================================
echo  BIOINTELLIGENCE - build
echo ================================================================
echo.

if not exist "run_biointelligence.py" (
    echo Run this from the folder that holds run_biointelligence.py.
    exit /b 1
)

echo [1/3] Running the test suite...
python -m pytest -q
if errorlevel 1 (
    echo.
    echo The test suite failed. The build stops here rather than packaging
    echo an application that is already known to be broken.
    exit /b 1
)

echo.
echo [2/3] Clearing the previous build...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo.
echo [3/3] Running PyInstaller...
python -m PyInstaller --noconfirm --clean BIOINTELLIGENCE.spec
if errorlevel 1 (
    echo.
    echo PyInstaller failed. The output above says why.
    exit /b 1
)

echo.
echo Built: dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe
endlocal
exit /b 0
