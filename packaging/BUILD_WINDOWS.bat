@echo off
REM ===========================================================================
REM  BIOINTELLIGENCE 1.0.0 - build the Windows application and its installer.
REM
REM  This is the only build script. Double-click it, or run it from a command
REM  prompt. Everything it prints is also written to build_log.txt.
REM
REM    BUILD_WINDOWS.bat              build, running the tests first
REM    BUILD_WINDOWS.bat nocheck      build without running the tests
REM    BUILD_WINDOWS.bat full         bundle every optional package too
REM
REM  A "full" build also ships the deep-learning stack that the single-cell
REM  pages reach for. That is about 2 GB of extra files. The default leaves
REM  it out, and those pages then report their package missing, exactly as
REM  they do from source when it is not installed.
REM
REM  What it does, in order:
REM    1. makes a virtual environment under .venv
REM    2. installs the fourteen packages the application needs to start
REM    3. installs the optional packages one at a time, and keeps going when
REM       one of them will not install on this machine
REM    4. runs the test suite in six processes, one after another
REM    5. builds dist\BIOINTELLIGENCE with PyInstaller
REM    6. builds installer\BIOINTELLIGENCE_Setup_1.0.0.exe, if Inno Setup is
REM       installed; says where to get it if not
REM ===========================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0.."

set "LOG=%CD%\build_log.txt"
echo BIOINTELLIGENCE 1.0.0 build log > "%LOG%"
echo %DATE% %TIME% >> "%LOG%"

echo.
echo  ===================================================================
echo   BIOINTELLIGENCE 1.0.0 - Windows build
echo  ===================================================================
echo   A full log is written to build_log.txt
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo   Python is not on PATH.
  echo   Install Python 3.11 or newer from python.org, tick
  echo   "Add python.exe to PATH" during setup, then run this again.
  goto :stop
)

REM -- 1. virtual environment ------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo   [1/6] Making the virtual environment...
  python -m venv .venv >> "%LOG%" 2>&1 || goto :failed
) else (
  echo   [1/6] Virtual environment already there.
)
set "PY=%CD%\.venv\Scripts\python.exe"

REM -- 2. what the application needs to start --------------------------------
echo   [2/6] Installing the packages the application needs to start...
"%PY%" -m pip install --upgrade pip wheel --quiet >> "%LOG%" 2>&1
"%PY%" -m pip install -r requirements.txt --quiet >> "%LOG%" 2>&1 || goto :core_failed
"%PY%" -m pip install pyinstaller pytest --quiet >> "%LOG%" 2>&1 || goto :core_failed

REM -- 3. the optional ones, one at a time -----------------------------------
REM  These are installed separately and failure is not fatal. Several have no
REM  Windows wheel, and the build used to stop on the first one that would
REM  not install, which is why nothing could be built at all.
echo   [3/6] Installing the optional packages ^(failures here are allowed^)...
"%PY%" tools\install_optional.py

REM -- 4. the tests -----------------------------------------------------------
if /i "%~1"=="nocheck" (
  echo   [4/6] Tests skipped - you passed "nocheck".
  echo   TESTS WERE SKIPPED >> "%LOG%"
  set "UNTESTED=1"
) else (
  echo   [4/6] Running the test suite in six processes...
  "%PY%" tools\run_tests.py
  if errorlevel 1 goto :tests_failed
)

REM -- 5. the application -----------------------------------------------------
if /i "%~1"=="full" (
  set "BIOINTEL_BUILD=full"
  echo   [5/6] Building the application ^(full: optional packages included^)...
) else (
  set "BIOINTEL_BUILD=lean"
  echo   [5/6] Building the application...
)
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
"%PY%" -m PyInstaller packaging\BIOINTELLIGENCE.spec --noconfirm --clean >> "%LOG%" 2>&1 || goto :pyinstaller_failed
if not exist "dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe" goto :pyinstaller_failed

REM  A build can produce an .exe that is missing a data file and so never
REM  opens a window. --self-check loads the catalogue, opens all 34 pages
REM  and says what it found, so the build fails here rather than on your
REM  machine later.
echo         checking the built application...
REM  "start /wait", not the path on its own: the application is built
REM  windowed, so cmd does not wait for it and errorlevel would be whatever
REM  the last command left behind.
start /wait "" "dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe" --self-check
if errorlevel 1 goto :selfcheck_failed
if exist "dist\BIOINTELLIGENCE\self_check.txt" type "dist\BIOINTELLIGENCE\self_check.txt"

REM -- 6. the installer -------------------------------------------------------
REM  Expanded outside the block below: cmd parses a block before expanding
REM  variables, and the ")" in "Program Files (x86)" would close it early.
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not exist "%ISCC%" (
  echo   [6/6] Inno Setup 6 is not installed, so no installer was made.
  echo         Get it from https://jrsoftware.org/isdl.php and run this
  echo         again, or just use dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe.
) else (
  echo   [6/6] Building the installer...
  "%ISCC%" "packaging\BIOINTELLIGENCE.iss" >> "%LOG%" 2>&1 || goto :inno_failed
)

echo.
echo  ===================================================================
echo   Done.
echo.
echo   Application:  dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe
if exist "installer\BIOINTELLIGENCE_Setup_1.0.0.exe" (
  echo   Installer:    installer\BIOINTELLIGENCE_Setup_1.0.0.exe
)
if defined UNTESTED (
  echo.
  echo   NOTE: the tests were skipped, so nothing here has been checked.
)
echo  ===================================================================
echo.
pause
exit /b 0

:core_failed
echo.
echo   One of the packages the application needs to start would not install.
echo   The last lines of build_log.txt say which one:
echo.
powershell -NoProfile -Command "Get-Content '%LOG%' -Tail 25" 2>nul
goto :stop

:tests_failed
echo.
echo   The tests did not pass, so nothing was built. The failing tests are
echo   named above.
echo.
echo   To build anyway, knowing it has not been checked:
echo       BUILD_WINDOWS.bat nocheck
goto :stop

:selfcheck_failed
echo.
echo   The application was built, but it failed its own self-check: the
echo   lines above say what was missing. dist\BIOINTELLIGENCE holds the
echo   build, but something it needs did not get packaged, so it would not
echo   open on another machine either.
goto :stop

:pyinstaller_failed
echo.
echo   PyInstaller did not produce dist\BIOINTELLIGENCE\BIOINTELLIGENCE.exe.
echo   The last lines of build_log.txt say why:
echo.
powershell -NoProfile -Command "Get-Content '%LOG%' -Tail 30" 2>nul
goto :stop

:inno_failed
echo.
echo   The application built, but Inno Setup did not finish. The application
echo   in dist\BIOINTELLIGENCE still works. The last lines of build_log.txt:
echo.
powershell -NoProfile -Command "Get-Content '%LOG%' -Tail 25" 2>nul
goto :stop

:failed
echo.
echo   The build stopped. The last lines of build_log.txt:
echo.
powershell -NoProfile -Command "Get-Content '%LOG%' -Tail 25" 2>nul
goto :stop

:stop
echo.
pause
exit /b 1
