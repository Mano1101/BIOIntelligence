@echo off
REM Build the Windows installer with Inno Setup.
REM Expects build_windows.bat to have produced dist\BIOINTELLIGENCE first.
setlocal

echo.
echo ================================================================
echo  BIOINTELLIGENCE - installer
echo ================================================================
echo.

if not exist "dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe" (
    echo The application has not been built yet.
    echo Run build_windows.bat first.
    exit /b 1
)

REM Expanded outside any block: cmd parses a block before expanding
REM variables, and the ')' inside the name would close the block early.
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not exist "%ISCC%" (
    echo Inno Setup 6 was not found.
    echo Install it from https://jrsoftware.org/isdl.php and run this again.
    exit /b 1
)

echo Building the installer...
"%ISCC%" "installer\BIOINTELLIGENCE.iss"
if errorlevel 1 (
    echo.
    echo Inno Setup failed. The output above says why.
    exit /b 1
)

echo.
echo The installer is in installer\Output.
endlocal
exit /b 0
