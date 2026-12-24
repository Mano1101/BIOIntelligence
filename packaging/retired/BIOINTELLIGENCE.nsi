; ===========================================================================
;  BIOINTELLIGENCE 1.0.0 - Windows online installer
;
;  Small download. The scientific stack (PySide6, RDKit, SciPy and the rest)
;  is fetched from PyPI during installation rather than bundled, which is why
;  this file is ~15 MB instead of ~1 GB. An internet connection is required
;  while installing; afterwards the application runs offline.
;
;  Installs per-user, so no administrator rights are needed.
;
;  The install directory is deliberately short. Windows limits a path to 260
;  characters, and PySide6 ships files whose own path is ~175 characters long:
;  installing into a folder more than a few levels deep makes pip fail with
;  "No such file or directory" partway through. That is a real failure this
;  project already hit.
; ===========================================================================

!define APPNAME        "BIOINTELLIGENCE"
!define APPVERSION     "1.0.0"

; Which edition this build is. Three installers come from this one script:
;   makensis -DEDITION=Essential ...
;   makensis -DEDITION=Research  ...
;   makensis -DEDITION=Complete  ...
; They differ only in which set of source files is downloaded after the
; application itself is installed. The application is identical in all three,
; so anyone can move up later from Research Hub -> Data packs without
; reinstalling.
!ifndef EDITION
  !define EDITION "Essential"
!endif
!if "${EDITION}" == "Essential"
  !define PROFILE     "essential"
  !define DATASIZE    "about 1.6 GB"
  !define DATADETAIL  "Sequence and annotation references: enough for the sequence, primer, cloning, CRISPR and peptide work to run offline."
!else if "${EDITION}" == "Research"
  !define PROFILE     "research"
  !define DATASIZE    "about 21 GB"
  !define DATADETAIL  "Everything in Essential, plus model-organism genomes, AlphaFold structures for human and the model organisms, ChEMBL and the metabolic models."
!else if "${EDITION}" == "Complete"
  !define PROFILE     "complete"
  !define DATASIZE    "about 70 GB"
  !define DATADETAIL  "Everything in Research, plus the larger reference sets and local AI model weights. The very large archives (the full PDB, BLAST nt, TrEMBL) are NOT downloaded: those are read from their own sites when needed."
!else
  !error "EDITION must be Essential, Research or Complete"
!endif
; The app claims this ID itself at startup (APP_USER_MODEL_ID in
; biointel/shell.py) so Windows shows biointel.ico on the taskbar instead
; of pythonw.exe's icon. Recorded here so the two stay in step.
!define APPUSERMODELID "BIOINTELLIGENCE.ResearchOS.Desktop.1"
!define PUBLISHER      "Manojkumar Munusamy"
!define PYVERSION      "3.12.10"
!define PYURL          "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"

Name "${APPNAME} ${APPVERSION} ${EDITION}"
OutFile "BIOINTELLIGENCE_Setup_${APPVERSION}_${EDITION}.exe"
Unicode True
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\${APPNAME}"
InstallDirRegKey HKCU "Software\${APPNAME}" "InstallDir"
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUnInstDetails show
BrandingText "${APPNAME} ${APPVERSION} ${EDITION}"
Icon "biointel.ico"
UninstallIcon "biointel.ico"

; Declared before the page macros, which reference $DataDir.
Var PythonExe
Var DataDir
Var DataDirPicked

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"

!define MUI_ICON   "..\biointel\assets\biointel.ico"
!define MUI_UNICON "..\biointel\assets\biointel.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${APPNAME} ${APPVERSION} - ${EDITION} edition"
!define MUI_WELCOMEPAGE_TEXT  "This installs the ${APPNAME} molecular research platform, ${EDITION} edition.$\r$\n$\r$\n${DATADETAIL}$\r$\n$\r$\nTwo things are downloaded while this runs:$\r$\n  1. the scientific packages - roughly 1 GB, 10-20 minutes;$\r$\n  2. the source data for this edition - ${DATASIZE}.$\r$\n$\r$\nYou will be asked where the application goes and, separately, which disk the source data goes on, so the data can sit on a different drive. Keep the computer online until it finishes.$\r$\n$\r$\nNo administrator rights are needed."
!insertmacro MUI_PAGE_WELCOME

!define MUI_DIRECTORYPAGE_TEXT_TOP "Where should the application itself go? Keep this path short - some of the packages have very long internal paths and Windows limits a path to 260 characters."
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "Application folder"
!insertmacro MUI_PAGE_DIRECTORY

; The source data is much larger than the application and often belongs on
; another drive, so it gets its own page rather than being buried in the
; application folder.
!define MUI_PAGE_HEADER_TEXT "Where should the source data go?"
!define MUI_PAGE_HEADER_SUBTEXT "${EDITION} edition: ${DATASIZE} of reference data"
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose the disk and folder for the reference data. This edition downloads ${DATASIZE}. A separate drive is fine - D:\BIOINTELLIGENCE Data, for example. Files already there with the right size are skipped rather than fetched again, and the free space is checked before anything is downloaded."
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "Source data folder"
!define MUI_DIRECTORYPAGE_VARIABLE $DataDir
!define MUI_PAGE_CUSTOMFUNCTION_PRE  DataDirDefault
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DataDirChosen
!insertmacro MUI_PAGE_DIRECTORY

!insertmacro MUI_PAGE_INSTFILES
; Launched through a function: MUI's own RUN handling passes the whole string
; to Exec, which takes a single command line and rejects a separate argument.
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApplication
!define MUI_FINISHPAGE_RUN_TEXT "Start ${APPNAME} now"
; Offered, not forced: this used to be ticked by default, so a text file
; opened over the application every time anyone installed it.
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\START_HERE.txt"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Open the notes (optional)"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"


Function .onInit
  ; A starting value only. DataDirDefault below replaces it with something
  ; that follows the application folder, once that has been chosen.
  StrCpy $DataDir "$LOCALAPPDATA\${APPNAME} Data"
  StrCpy $DataDirPicked "0"
FunctionEnd

Function DataDirDefault
  ; Put the data on the same drive as the application by default.
  ;
  ; This page used to open on AppData whatever the user had just chosen for
  ; the application, so someone who installed to D: and pressed Next here
  ; got 21 GB on C: without ever seeing a path they disagreed with. The
  ; default now follows the application folder, and the page still lets it
  ; be changed to anywhere.
  ;
  ; A folder the user typed or browsed to is never overwritten: once they
  ; have chosen, going Back and changing the application folder leaves
  ; their data folder alone.
  Call ComputeDataDefault          ; leaves the suggestion in $3
  ${If} $DataDirPicked == "1"
    Return                         ; the user typed their own: leave it
  ${EndIf}
  StrCpy $DataDir $3
FunctionEnd

Function ComputeDataDefault
  ; The suggestion: same drive as the application, at its root.
  StrCpy $0 $INSTDIR 2             ; the drive, e.g. "D:"
  StrCpy $2 $0 "" 1                ; the second character
  ${If} $2 == ":"
    StrCpy $3 "$0\${APPNAME} Data"
  ${Else}
    ; A UNC path or anything else without a drive letter: keep the data
    ; beside the application rather than guessing a drive.
    StrCpy $3 "$INSTDIR\Data"
  ${EndIf}
FunctionEnd

Function DataDirChosen
  ; Latch only on a real change. Pressing Next on the suggested folder is
  ; not a choice to pin: if the user then goes back and moves the
  ; application to another drive, the data should follow it there.
  Call ComputeDataDefault
  ${If} $DataDir != $3
    StrCpy $DataDirPicked "1"
  ${EndIf}
FunctionEnd

Function LaunchApplication
  Exec '"$INSTDIR\py\Scripts\pythonw.exe" "$INSTDIR\run_biointelligence.py"'
FunctionEnd

; --------------------------------------------------------------------------
;  Find a usable Python, or install one.
; --------------------------------------------------------------------------
Function FindPython
  StrCpy $PythonExe ""

  DetailPrint "Looking for Python 3.10 or newer..."
  ; The py launcher knows about every Python on the machine.
  nsExec::ExecToStack '"$SYSDIR\cmd.exe" /c py -3 -c "import sys;print(sys.executable)" 2>nul'
  Pop $0
  Pop $1
  ${If} $0 == 0
    ${If} $1 != ""
      StrCpy $1 $1 -2            ; strip the trailing newline
      StrCpy $PythonExe $1
      DetailPrint "Found: $PythonExe"
      Return
    ${EndIf}
  ${EndIf}

  nsExec::ExecToStack '"$SYSDIR\cmd.exe" /c python -c "import sys;print(sys.executable)" 2>nul'
  Pop $0
  Pop $1
  ${If} $0 == 0
    ${If} $1 != ""
      StrCpy $1 $1 -2
      StrCpy $PythonExe $1
      DetailPrint "Found: $PythonExe"
      Return
    ${EndIf}
  ${EndIf}

  ; Nothing usable: fetch the official installer and run it for this user only.
  DetailPrint "No Python found. Downloading Python ${PYVERSION} from python.org..."
  DetailPrint "(about 25 MB)"
  nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -Command \
    "$$ProgressPreference=$\'SilentlyContinue$\'; \
     Invoke-WebRequest -Uri $\'${PYURL}$\' -OutFile $\'$TEMP\python-setup.exe$\' -UseBasicParsing"'
  Pop $0
  ${If} $0 != 0
    DetailPrint "The download failed. Check the internet connection and run this installer again."
    Abort "Could not download Python. Please check your internet connection."
  ${EndIf}

  DetailPrint "Installing Python ${PYVERSION} (this takes a minute)..."
  nsExec::ExecToLog '"$TEMP\python-setup.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_launcher=1'
  Pop $0
  Delete "$TEMP\python-setup.exe"

  ; A freshly installed per-user Python lands here; PATH is not refreshed in
  ; this process, so the path is used directly rather than through PATH.
  StrCpy $PythonExe "$LOCALAPPDATA\Programs\Python\Python312\python.exe"
  ${IfNot} ${FileExists} "$PythonExe"
    StrCpy $PythonExe "$LOCALAPPDATA\Programs\Python\Python312-32\python.exe"
  ${EndIf}
  ${IfNot} ${FileExists} "$PythonExe"
    Abort "Python was installed but could not be located afterwards. Restart the computer and run this installer again."
  ${EndIf}
  DetailPrint "Installed: $PythonExe"
FunctionEnd

; --------------------------------------------------------------------------
Section "BIOINTELLIGENCE" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"

  ; Refuse an install path long enough to break pip partway through.
  StrLen $0 "$INSTDIR"
  ${If} $0 > 60
    MessageBox MB_OK|MB_ICONSTOP "The chosen folder is too deep.$\r$\n$\r$\nWindows limits a path to 260 characters, and some of the packages this installs have very long internal paths. Choose a short folder such as:$\r$\n$\r$\n    $LOCALAPPDATA\${APPNAME}$\r$\n    C:\${APPNAME}"
    Abort
  ${EndIf}

  DetailPrint "Copying the application..."
  File /r "src\*.*"

  Call FindPython

  DetailPrint ""
  DetailPrint "Creating a private Python environment..."
  nsExec::ExecToLog '"$PythonExe" -m venv "$INSTDIR\py"'
  Pop $0
  ${If} $0 != 0
    Abort "Could not create the Python environment. See the details above."
  ${EndIf}

  DetailPrint ""
  DetailPrint "Downloading the scientific packages. This is the long part:"
  DetailPrint "10-20 minutes and roughly 1 GB. The window may look still."
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check'
  Pop $0
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -m pip install -r "$INSTDIR\requirements.txt" --disable-pip-version-check'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONSTOP "Downloading the packages failed.$\r$\n$\r$\nThe usual cause is the internet connection dropping. Run this installer again - it continues from where pip left off."
    Abort "Package installation failed."
  ${EndIf}

  ; Optional extras. Their absence is reported inside the application, so a
  ; failure here must not fail the installation.
  DetailPrint ""
  DetailPrint "Adding optional extras (RNA folding, PyDESeq2)..."
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -m pip install ViennaRNA --disable-pip-version-check'
  Pop $0
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -m pip install pydeseq2 --disable-pip-version-check'
  Pop $0

  DetailPrint ""
  DetailPrint "Checking that the application starts..."
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -c "import PySide6, Bio, rdkit, numpy, pandas, scipy, biotite; print(\"all core packages import\")"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "The packages installed, but one of them will not load. The application may not start. The details pane above shows which one."
  ${EndIf}

  ; ---- the source data for this edition
  ;
  ; This used to be left to the user to find afterwards, which meant the
  ; application was installed with nothing to work on. It downloads here,
  ; into the folder chosen on its own page. A source already present with
  ; the right size is skipped, and a half-finished one resumes, so running
  ; this installer again is safe and does not start over.
  ; A last check before committing to a download this size. Someone who
  ; changed the application folder and pressed Next through the data page
  ; could otherwise find ${DATASIZE} on a drive they did not choose, with
  ; the first sign of it being a full disk.
  MessageBox MB_OKCANCEL|MB_ICONQUESTION \
    "About to download ${DATASIZE} of reference data to:$\r$\n$\r$\n    $DataDir$\r$\n$\r$\nIs that the right disk?$\r$\n$\r$\nOK downloads it now. Cancel skips the download - the application still installs, and Research Hub -> Data packs lets you choose another disk and download there." \
    IDOK DownloadData
    DetailPrint "Data download skipped at the user's request."
    DetailPrint "Choose a disk in Research Hub -> Data packs to download later."
    Goto DataDone
  DownloadData:

  DetailPrint ""
  DetailPrint "----------------------------------------------------------"
  DetailPrint "Downloading the ${EDITION} source data (${DATASIZE})"
  DetailPrint "into: $DataDir"
  DetailPrint "----------------------------------------------------------"
  CreateDirectory "$DataDir"
  nsExec::ExecToLog '"$INSTDIR\py\Scripts\python.exe" -m biointel.install_data     --profile ${PROFILE} --folder "$DataDir" --edition ${EDITION}'
  Pop $0
  ${If} $0 == 0
    DetailPrint "The source data is in place."
  ${ElseIf} $0 == 3
    MessageBox MB_OK|MB_ICONEXCLAMATION "There is not enough free space on that disk for the ${EDITION} data (${DATASIZE}).$\r$\n$\r$\nThe application is installed and will start. Open Research Hub -> Data packs to choose another disk, or a smaller profile, and download there."
  ${Else}
    MessageBox MB_OK|MB_ICONEXCLAMATION "Some of the source data did not download. The details pane above says which.$\r$\n$\r$\nThe application is installed and will start. The pages that need a missing source will say so, and Research Hub -> Data packs will resume the download - nothing already fetched is downloaded twice."
  ${EndIf}

  DataDone:

  ; Recorded so the application opens on the right folder, and so the
  ; uninstaller can offer to remove it.
  WriteRegStr HKCU "Software\${APPNAME}" "DataDir"  "$DataDir"
  WriteRegStr HKCU "Software\${APPNAME}" "Edition"  "${EDITION}"
  WriteRegStr HKCU "Software\${APPNAME}" "Profile"  "${PROFILE}"

  ; ---- shortcuts
  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" \
                 "$INSTDIR\py\Scripts\pythonw.exe" \
                 '"$INSTDIR\run_biointelligence.py"' \
                 "$INSTDIR\biointel\assets\biointel.ico" 0 SW_SHOWNORMAL "" \
                 "Molecular research platform"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Uninstall ${APPNAME}.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" \
                 "$INSTDIR\py\Scripts\pythonw.exe" \
                 '"$INSTDIR\run_biointelligence.py"' \
                 "$INSTDIR\biointel\assets\biointel.ico" 0 SW_SHOWNORMAL "" \
                 "Molecular research platform"

  ; ---- registry and uninstaller
  WriteRegStr HKCU "Software\${APPNAME}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\${APPNAME}" "Version" "${APPVERSION}"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  !define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPNAME}"
  WriteRegStr   HKCU "${UNINSTKEY}" "DisplayName"     "${APPNAME} ${APPVERSION}"
  WriteRegStr   HKCU "${UNINSTKEY}" "DisplayVersion"  "${APPVERSION}"
  WriteRegStr   HKCU "${UNINSTKEY}" "Publisher"       "${PUBLISHER}"
  WriteRegStr   HKCU "${UNINSTKEY}" "DisplayIcon"     "$INSTDIR\biointel\assets\biointel.ico"
  WriteRegStr   HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr   HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINSTKEY}" "EstimatedSize" "$0"

  DetailPrint ""
  DetailPrint "Done. ${APPNAME} is in the Start menu and on the desktop."
  DetailPrint "The first start takes 10-20 seconds."
SectionEnd

; --------------------------------------------------------------------------
Section "Uninstall"
  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\Uninstall ${APPNAME}.lnk"
  RMDir  "$SMPROGRAMS\${APPNAME}"

  ; Only what the installer put here. A project folder the user saved inside
  ; the install directory would be destroyed by a blind recursive delete, so
  ; the known subfolders are removed by name.
  RMDir /r "$INSTDIR\py"
  RMDir /r "$INSTDIR\biointel"
  RMDir /r "$INSTDIR\tests"
  RMDir /r "$INSTDIR\installer"
  Delete "$INSTDIR\*.bat"
  Delete "$INSTDIR\*.spec"
  Delete "$INSTDIR\*.md"
  Delete "$INSTDIR\*.txt"
  Delete "$INSTDIR\run_biointelligence.py"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"

  ; The source data can be tens of gigabytes and was downloaded once over
  ; someone's connection, so it is never deleted without being asked -- and
  ; the folder may be one the user also keeps their own files in.
  ReadRegStr $0 HKCU "Software\${APPNAME}" "DataDir"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0\*.*"
    MessageBox MB_YESNO|MB_ICONQUESTION "Also delete the downloaded source data?$\r$\n$\r$\n    $0$\r$\n$\r$\nThis can be tens of gigabytes and takes a long time to download again. Choose No to keep it for a future install." IDNO KeepData
      RMDir /r "$0"
    KeepData:
  ${EndIf}

  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPNAME}"
  DeleteRegKey HKCU "Software\${APPNAME}"
SectionEnd
