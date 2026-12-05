@echo off
setlocal DisableDelayedExpansion
rem other software's Python settings must not reach PeterPiper's private Python
set "PYTHONHOME="
set "PYTHONPATH="
title PeterPiper
rem ===================================================================
rem  PeterPiper - the only file you need to double-click.
rem
rem  First time on a computer: it installs what it needs (about 5 min,
rem  needs internet once). Every time after that: it just opens, and
rem  everything runs on this computer (nothing is uploaded).
rem
rem  4.4: ONE folder, "PeterPiper", for every version from now on - this
rem  file is PeterPiper.bat in every version. PeterPiper updates itself in
rem  this folder. Your data is never touched. The files that were replaced
rem  are kept in _update_backup. The version shown in this window is read
rem  from the program (app\peterpiper\__init__.py).
rem
rem  The install (the packages) lives in  %USERPROFILE%\.PeterPiper\venv
rem  - one install for every version from 4.4 on. An install made by
rem  PeterPiper 4.3 or older (%USERPROFILE%\.PeterPiperV4.x) is never
rem  used, copied or moved: the first start of this folder installs once.
rem  The stamps venv\installed_requirements.txt (and, when the compatible
rem  versions were installed, venv\installed_requirements-compatible.txt)
rem  are copies of the package lists the installed packages came from. When
rem  an update brings another list, the next start gets the packages that
rem  changed into the same install (a few minutes, once) and then opens.
rem  (Delete the venv folder to start fresh.) IT / testing: set PETERPIPER_HOME
rem  to put the install somewhere else; set PETERPIPER_INSTALL_ONLY=1 to
rem  install / check only, without opening the app; set
rem  PETERPIPER_NO_SHORTCUTS=1 to make no shortcuts.
rem  "PeterPiper.bat --selftest [folder]" installs if needed, then runs
rem  PeterPiper's self-test in this window instead of opening it.
rem
rem  4.0: the SAME folder runs on a Mac with PeterPiper.command. If no
rem  suitable Python (64-bit 3.10 - 3.14) is on this computer, this file
rem  offers to download one with the small "uv" tool (a pinned uv release,
rem  checked against its SHA-256 before it runs; Python from the official
rem  python-build-standalone builds), all inside %USERPROFILE%\.PeterPiper.
rem  PETERPIPER_UV=yes / no answers that question without asking;
rem  PETERPIPER_USE_UV=1 skips the search and always uses uv (testing);
rem  PETERPIPER_UV_FILE=<file> uses a copy of the uv zip already on this
rem  computer (no download; still checked against the SHA-256).
rem
rem  Each start shows the PeterPiper logo in this window (drawn with
rem  block characters, app\peterpiper\assets\logo_*.txt) and, the first
rem  time, puts a PeterPiper shortcut with the logo icon next to this file,
rem  on the Desktop and in the Start menu (a .bat file cannot have its own
rem  icon). The shortcuts are made again if this folder is moved.
rem
rem  Package versions: app\requirements.txt lists the exact versions the
rem  app was tested with. If they cannot be installed on this computer,
rem  app\requirements-compatible.txt is used instead and the window says
rem  so. The versions really installed are written to
rem  venv\installed_versions.txt (with the SHA-256 of the list they came from)
rem ===================================================================

set "HERE=%~dp0"
set "APP=%HERE%app"
set "HOME_DIR=%USERPROFILE%\.PeterPiper"
if defined PETERPIPER_HOME set "HOME_DIR=%PETERPIPER_HOME%"
set "ENV=%HOME_DIR%\venv"
rem a log per launch, so a second copy of the app can open while one is running
set "LOG=%HOME_DIR%\error_%RANDOM%%RANDOM%.txt"
set "STAMP=%ENV%\installed_requirements.txt"
set "STAMPC=%ENV%\installed_requirements-compatible.txt"
set "UPDATED="
rem 4.4: the version shown in this window (e.g. 4.4) is read from the program:
rem the line  __version__ = "4.4.0"  of app\peterpiper\__init__.py
set "PPVER="
if exist "%APP%\peterpiper\__init__.py" for /f "usebackq tokens=1,3" %%A in ("%APP%\peterpiper\__init__.py") do if "%%A"=="__version__" if not defined PPVER set "PPVER=%%~B"
if defined PPVER for /f "tokens=1,2 delims=." %%A in ("%PPVER%") do set "PPVER=%%A.%%B"
if defined PPVER title PeterPiper %PPVER%
set "ONLY="
if "%PETERPIPER_INSTALL_ONLY%"=="1" set "ONLY=1"
set "SELFTEST="
if /i "%~1"=="--selftest" set "SELFTEST=1"
rem the messages below wait for a key press, except in install-only / self-test mode
set "WAIT=pause"
if defined ONLY set "WAIT=rem"
if defined SELFTEST set "WAIT=rem"
rem nobody to answer a question (install-only / self-test): never download unasked
set "NOASK="
if defined ONLY set "NOASK=1"
if defined SELFTEST set "NOASK=1"
rem the uv tool, used only when no suitable Python is found (pinned release
rem and the SHA-256 of its Windows x86_64 zip, as published with that release;
rem these names must not start with UV_: :uvenv clears every UV_ setting)
set "PPUV_VERSION=0.12.24"
set "PPUV_ASSET=uv-x86_64-pc-windows-msvc.zip"
set "PPUV_SHA256=7c38608c8a18ee137d748a1773053b07ec8f3a30fab49aebaa6f4e4efeceb019"
set "PPUV_PY=3.11"
set "UVEXE=%HOME_DIR%\uv\uv.exe"
set "FRESH="
set "COMPAT="
set "ASSETS=%APP%\peterpiper\assets"

rem ---- 1. Opened from inside the zip? ------------------------------
if not exist "%APP%\PeterPiper.py" goto notextracted
if not exist "%APP%\requirements.txt" goto notextracted

if not exist "%HOME_DIR%" mkdir "%HOME_DIR%"

rem ---- 2. Installed and up to date? Then just open ------------------
rem 4.4: one install for every version (HOME_DIR). An install made by
rem PeterPiper 4.3 or older is never used, copied or moved.
if not exist "%ENV%\Scripts\pythonw.exe" goto install
if not exist "%STAMP%" goto install
rem the private Python stops working if the Python it was made from is
rem uninstalled: then it is set up again
"%ENV%\Scripts\python.exe" -c "" <nul >nul 2>&1 || goto install
rem 4.4: the stamps are copies of the package lists the installed packages
rem came from. They differ after an update that brought another list: then
rem the packages that changed are fetched into the same install (:install)
fc /b "%STAMP%" "%APP%\requirements.txt" >nul 2>&1 || goto pkgchanged
if not exist "%STAMPC%" goto launch
fc /b "%STAMPC%" "%APP%\requirements-compatible.txt" >nul 2>&1 || goto pkgchanged
goto launch

:pkgchanged
set "UPDATED=1"

rem ===================================================================
:install
set "FRESH=1"
if not defined ONLY cls
call :logo
if defined UPDATED goto updatedtext
echo   PeterPiper %PPVER% - first-time setup
echo   ---------------------------------
echo.
echo   Installing what PeterPiper needs. This happens only once
echo   and takes about 5 minutes. Please keep this window open.
echo   From now on PeterPiper updates itself in this folder and keeps
echo   this one install: a new version does not install again.
echo.
title PLEASE WAIT FOR INSTALLATIONS - do not close this window
echo   ############################################################
echo   #                                                          #
echo   #          PLEASE WAIT FOR INSTALLATIONS TO FINISH         #
echo   #                                                          #
echo   #   This takes about 5 minutes, only the first time.       #
echo   #   The window may LOOK FROZEN for several minutes - that  #
echo   #   is normal, it is still working. DO NOT CLOSE IT.       #
echo   #   PeterPiper opens by itself when it is installed.       #
echo   #                                                          #
echo   ############################################################
echo.
goto findpython
:updatedtext
echo   PeterPiper %PPVER% - packages for the new version
echo   -------------------------------------------------
echo.
echo   PeterPiper was updated - getting the packages it needs
echo   (a few minutes, once). Only the packages that changed are
echo   downloaded. Please keep this window open: it may LOOK FROZEN
echo   for a few minutes - that is normal, it is still working.
echo   PeterPiper opens by itself when it is done.
echo.
title PLEASE WAIT - PeterPiper is getting its packages - do not close this window
rem 4.4: after an update PeterPiper starts this file as its very last step, so
rem the copy that is closing may still hold the packages for a moment: wait 3 s
"%SystemRoot%\System32\ping.exe" -n 4 127.0.0.1 >nul 2>&1
:findpython

rem ---- find 64-bit Python: 3.11 - 3.14 first, because the exact tested
rem      package versions exist for these; then 3.10, which gets the
rem      compatible versions. Each probe reads from nul, so a launcher that
rem      offers to install a missing version cannot wait for an answer.
set "PY="
set "ANYPY="
if "%PETERPIPER_USE_UV%"=="1" goto finduv
for %%V in (3.11 3.12 3.13 3.14 3.10) do if not defined PY call :trypy py -%%V
if not defined PY call :trypy py -3
if not defined PY call :trypy python
if not defined PY call :trypy python3
:finduv
rem 4.0: none found - a Python uv downloaded earlier, else offer to download one
set "UVFAIL="
if not defined PY call :uvfind
if not defined PY call :uvoffer
if defined UVFAIL goto uvfail
if not defined PY if defined ANYPY goto badpython
if not defined PY goto nopython
echo   Using:
call %PY% --version
echo.

rem a long install path breaks the install: Windows limits a path to 260
rem characters (unless "long paths" are turned on) and the longest file in
rem the packages needs about 170 of them
set "LONGOK="
reg query "HKLM\SYSTEM\CurrentControlSet\Control\FileSystem" /v LongPathsEnabled 2>nul | "%SystemRoot%\System32\findstr.exe" /c:"0x1" >nul && set "LONGOK=1"
if defined LONGOK goto pathok
call %PY% -c "import sys;sys.exit(7 if len(sys.argv[1])>85 else 0)" "%ENV%" <nul
if errorlevel 7 if not errorlevel 8 goto longpath
:pathok
if not exist "%ENV%\Scripts\python.exe" goto makevenv
"%ENV%\Scripts\python.exe" -m pip --version <nul >nul 2>&1 && goto havevenv
echo   The private Python from an earlier attempt does not work any more
echo   - setting it up again.
:makevenv
echo   [1/3] Setting up a private Python ...
echo         (about 10-30 seconds; nothing is downloaded yet)
call %PY% -m venv --clear "%ENV%"
if errorlevel 1 goto venvfail
:havevenv
set "VPY=%ENV%\Scripts\python.exe"

rem ignore any pip settings that could change where packages come from
for /f "tokens=1 delims==" %%V in ('set PIP_ 2^>nul') do set "%%V="
set "PIP_CONFIG_FILE=nul"
rem ready-made packages (wheels) only, from the official index over https,
rem into the private Python only; pip itself is never upgraded
set "PIPOPT=--require-virtualenv --index-url https://pypi.org/simple --only-binary=:all: --no-input --disable-pip-version-check --no-cache-dir --progress-bar on"

rem the exact tested versions exist for Python 3.11 - 3.14 only (not 3.14.1:
rem networkx, needed by scikit-image, refuses that one release)
"%VPY%" -c "import sys;sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,14) and sys.version_info[:3]!=(3,14,1) else 1)"
if errorlevel 1 goto compatonly
set "LIST=requirements.txt - the exact versions PeterPiper was tested with"
set "LISTFILE=requirements.txt"
echo   [2/3] Downloading packages: the exact versions PeterPiper was
echo         tested with - about 250 MB, progress bars below ...
echo.
echo   PLEASE WAIT: when the text stops at "Installing collected packages"
echo   it is still working (2-5 minutes). Do not close this window.
echo   Every few seconds a "still working" line says what it is doing.
echo.
call :pipinstall "%APP%\requirements.txt"
if not errorlevel 1 goto check
echo.
echo   The exact tested versions could not be installed on this computer
echo   - the message above says why. Trying the compatible versions instead ...
echo.
goto compat

:compatonly
echo   This Python cannot use the exact tested package versions - they
echo   need Python 3.11 - 3.14 (not 3.14.1) - so compatible versions are installed.
echo.
:compat
set "COMPAT=1"
set "LIST=requirements-compatible.txt - compatible versions, NOT the exact tested ones"
set "LISTFILE=requirements-compatible.txt"
echo   [2/3] Downloading packages: compatible versions - about 250 MB,
echo         progress bars below ...
echo.
echo   PLEASE WAIT: when the text stops at "Installing collected packages"
echo   it is still working (2-5 minutes). Do not close this window.
echo   Every few seconds a "still working" line says what it is doing.
echo.
call :pipinstall "%APP%\requirements-compatible.txt"
if errorlevel 1 goto pipfail

:check
echo.
echo   [3/3] Checking that every package loads (about 10-30 seconds) ...
call :checkpkgs
if errorlevel 1 goto checkfail

rem record what was really installed (for methods sections and bug reports)
> "%ENV%\installed_versions.txt" echo # PeterPiper %PPVER% install, %DATE% %TIME%
>> "%ENV%\installed_versions.txt" echo # package list: %LIST%
"%VPY%" -c "import sys,hashlib;print('# SHA-256 of that list: '+hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "%APP%\%LISTFILE%" >> "%ENV%\installed_versions.txt"
"%VPY%" -c "import sys,platform;print('# Python '+sys.version.split()[0]+', '+platform.platform())" >> "%ENV%\installed_versions.txt"
"%VPY%" -m pip freeze --disable-pip-version-check >> "%ENV%\installed_versions.txt"
rem 4.4: the stamps - copies of the package lists these packages came from
rem (requirements.txt always: it is what every start compares first; the
rem compatible list only when it was the one installed)
copy /y "%APP%\requirements.txt" "%STAMP%" >nul
if defined COMPAT copy /y "%APP%\requirements-compatible.txt" "%STAMPC%" >nul
if not defined COMPAT if exist "%STAMPC%" del "%STAMPC%" >nul 2>&1

echo.
title PeterPiper %PPVER%
echo   Setup finished.
if not defined COMPAT goto setupdone
echo.
echo   NOTE: this computer got COMPATIBLE package versions, not the exact
echo   ones PeterPiper was tested with. The app works the same way; for
echo   published work, report the versions listed in
echo   "%ENV%\installed_versions.txt"
echo.
echo   To try the exact tested versions again later (for example after
echo   installing 64-bit Python 3.13, or with a working connection to
echo   pypi.org), delete the folder
echo   "%ENV%"
echo   and double-click this file again.
echo.
%WAIT%
:setupdone
if defined ONLY goto installonly
echo   Opening PeterPiper ...
ping -n 3 127.0.0.1 >nul

rem ===================================================================
:launch
if defined SELFTEST goto selftest
if defined ONLY goto installonly
title PeterPiper %PPVER%
cls
call :logo
rem the first start after an install is the slowest (Python prepares the packages)
if defined FRESH (echo   Starting PeterPiper - the window opens in about 10-20 seconds.) else echo   Starting PeterPiper - the window opens in a few seconds.
echo   PeterPiper %PPVER% runs in its own window.
echo   Keep this window open while you work - it closes by itself when you
echo   quit PeterPiper.
echo.
call :shortcuts
rem pythonw opens the window with no console; anything printed (a Python
rem error, or a crash report from -X faulthandler) goes to the log so a
rem problem is never lost. Started directly, not with "start": "start"
rem does not hand the log file to pythonw. A crash inside Windows / Qt code
rem gives a NEGATIVE exit code, which "if errorlevel 1" would miss ("||"
rem does not miss it).
rem 4.4: ONE line on purpose. PeterPiper may replace this very file while it
rem runs (an update in this folder), and cmd.exe reads a .bat line by line
rem from the disk: whatever follows the program's end must already be read.
rem So everything after pythonw is on this line, and a crash goes to a label
rem (:crashed - keep that name in every version), which cmd looks up afresh.
"%ENV%\Scripts\pythonw.exe" -X faulthandler "%APP%\PeterPiper.py" 2> "%LOG%" && (del "%LOG%" >nul 2>&1 & exit /b 0) || goto crashed

:installonly
echo.
if not defined FRESH echo   Already installed and up to date - nothing was downloaded.
echo   PETERPIPER_INSTALL_ONLY=1: install checked in "%ENV%"
echo   The app was not opened.
exit /b 0

rem 4.0: "PeterPiper.bat --selftest [folder]" - the self-test in this window
:selftest
echo.
if not defined FRESH echo   Already installed and up to date - nothing was downloaded.
echo   Running the PeterPiper self-test with "%ENV%" ...
echo.
"%ENV%\Scripts\python.exe" -X faulthandler "%APP%\PeterPiper.py" --selftest %2 %3
exit /b %errorlevel%

rem ===================================================================
:notextracted
echo.
echo   PeterPiper cannot run from inside the zip file.
echo.
echo   1. Close this window.
echo   2. Right-click the zip file and choose  "Extract All..."
echo   3. Open the extracted folder and double-click  PeterPiper.bat
echo.
echo   Tip: extract it somewhere simple like  D:\PeterPiper
echo   (not OneDrive, not a network drive).
echo.
%WAIT%
exit /b 1

:nopython
echo.
echo   Python is not installed on this computer.
echo.
echo   1. Go to  https://www.python.org/downloads/windows/
echo   2. Download Python 3.13 (or 3.12 / 3.11), "Windows installer (64-bit)",
echo      and run it.
echo   3. IMPORTANT: on the first screen tick  "Add python.exe to PATH".
echo   4. Then double-click  PeterPiper.bat  again.
echo.
if defined UVARCH echo   (Or double-click PeterPiper.bat again and answer Y when it offers
if defined UVARCH echo   to download Python by itself.)
if defined UVARCH echo.
%WAIT%
exit /b 1

:uvfail
echo.
echo   Python could not be downloaded automatically (the message above says
echo   why). Nothing was installed and nothing of yours was changed.
echo   Usually: no internet, or a firewall blocking github.com.
echo.
echo   Instead, install Python yourself:
echo   1. Go to  https://www.python.org/downloads/windows/
echo   2. Download Python 3.13 (or 3.12 / 3.11), "Windows installer (64-bit)",
echo      and run it. On the first screen tick  "Add python.exe to PATH".
echo   3. Then double-click  PeterPiper.bat  again.
echo.
%WAIT%
exit /b 1

:badpython
echo.
echo   This computer's Python cannot run PeterPiper:
call %ANYPY% --version <nul
echo   PeterPiper needs 64-bit Python 3.10 - 3.14 (3.11 - 3.14 is best).
echo   Python 3.15 and newer are not supported yet (the packages PeterPiper
echo   needs are not available for them), and 32-bit Python does not work.
echo   You can keep your Python: the one below is installed next to it.
echo   Install Python 3.13 from https://www.python.org/downloads/windows/
echo   ("Windows installer (64-bit)", tick "Add python.exe to PATH"),
echo   then double-click this file again.
echo.
%WAIT%
exit /b 1

:venvfail
echo.
echo   Could not set up the private Python (the message above says why).
echo   Most often: the folder is on OneDrive or a network drive. Move the
echo   PeterPiper folder to a local drive (e.g. D:\PeterPiper) and
echo   try again. If antivirus showed an alert, check it with IT first.
echo.
%WAIT%
exit /b 1

:checkfail
echo.
echo   The packages were downloaded, but the check that they load FAILED
echo   (the message above says which one). Most often antivirus blocked or
echo   removed a file, or the download was cut off. Delete the folder
echo   "%ENV%"
echo   and double-click this file again (a completely fresh install). If it
echo   fails again, send a screenshot of this window to whoever maintains
echo   PeterPiper.
echo.
%WAIT%
exit /b 1

:pipfail
echo.
echo   Downloading the packages failed (the message above says why).
echo   Usually: no internet, or a firewall blocking pypi.org.
echo   Fix the connection and double-click this file again - it carries
echo   on from where it stopped. If it keeps failing, delete the folder
echo   "%ENV%"
echo   and try again (a completely fresh install).
echo.
%WAIT%
exit /b 1

:longpath
echo.
echo   The install folder's path is too long for Windows (over 85 characters):
echo   "%ENV%"
echo   Set PETERPIPER_HOME to a folder with a short path (for example C:\PeterPiper),
echo   or ask IT to turn on Windows long paths, then double-click this file
echo   again.
echo.
%WAIT%
exit /b 1

:crashed
>> "%LOG%" echo PeterPiper %PPVER% exit code %errorlevel%
echo.
echo   PeterPiper closed unexpectedly. Opening the error report ...
echo   (Send that file to whoever maintains PeterPiper.)
echo.
start "" notepad "%LOG%"
pause
exit /b 1

rem ---- 4.0 helper: uv's settings - everything stays in HOME_DIR (its Python,
rem      its cache); uv settings of other software are ignored; uv only uses
rem      the Pythons it downloaded itself
:uvenv
for /f "tokens=1 delims==" %%V in ('set UV_ 2^>nul') do set "%%V="
set "UV_PYTHON_INSTALL_DIR=%HOME_DIR%\python"
set "UV_PYTHON_BIN_DIR=%HOME_DIR%\python\bin"
set "UV_CACHE_DIR=%HOME_DIR%\uv\cache"
set "UV_NO_CONFIG=1"
set "UV_PYTHON_PREFERENCE=only-managed"
exit /b 0

rem ---- 4.0 helper: the Python that uv downloaded at an earlier install (no
rem      question, nothing downloaded); sets PY when it is there and works
:uvfind
if not exist "%UVEXE%" exit /b 0
call :uvenv
set "UVPY="
for /f "delims=" %%P in ('call "%UVEXE%" python find %PPUV_PY% 2^>nul ^<nul') do if not defined UVPY set "UVPY=%%P"
if not defined UVPY exit /b 0
if not exist "%UVPY%" exit /b 0
"%UVPY%" -c "import sys;sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,14) and sys.maxsize>2**32 else 1)" <nul >nul 2>&1 || exit /b 0
rem PY holds the path WITH its quotes; set through a FOR variable, so a folder
rem name with & or brackets cannot break the line
for %%A in ("%UVPY%") do set PY=%%A
exit /b 0

rem ---- 4.0 helper: no suitable Python - offer to download one with uv.
rem      Yes: a PINNED uv release is downloaded (PowerShell), its SHA-256 must
rem      equal PPUV_SHA256 (else it is deleted and nothing runs), then uv
rem      downloads Python %PPUV_PY% into HOME_DIR\python (no registry entry, no
rem      PATH change) and PY is set to it. A problem sets UVFAIL.
:uvoffer
set "UVARCH="
if /i "%PROCESSOR_ARCHITECTURE%"=="AMD64" set "UVARCH=1"
if /i "%PROCESSOR_ARCHITEW6432%"=="AMD64" set "UVARCH=1"
rem Windows on Arm runs the x64 build (Windows 11 emulates it)
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "UVARCH=1"
if not defined UVARCH exit /b 0
set "ANS=%PETERPIPER_UV%"
if "%PETERPIPER_USE_UV%"=="1" if not defined ANS set "ANS=yes"
if defined ANS goto uvanswer
if defined NOASK exit /b 0
echo.
echo   No suitable Python was found on this computer.
echo.
echo   PeterPiper needs Python 3.11+. Download it automatically now
echo   (about 40 MB, from the official uv / python-build-standalone releases)?
echo   It goes into PeterPiper's own folder only:
echo   "%HOME_DIR%"
echo.
set /p "ANS=  Type Y and press Enter for yes, or N for no [Y/n]: "
:uvanswer
if defined ANS set "ANS=%ANS:"=%"
if not defined ANS set "ANS=y"
if /i not "%ANS:~0,1%"=="y" exit /b 0
echo.
echo   Getting Python with uv %PPUV_VERSION% ...
if not exist "%HOME_DIR%\uv" mkdir "%HOME_DIR%\uv"
set "PP_UV_URL=https://github.com/astral-sh/uv/releases/download/%PPUV_VERSION%/%PPUV_ASSET%"
set "PP_UV_FILE=%HOME_DIR%\uv\%PPUV_ASSET%"
set "PP_UV_DIR=%HOME_DIR%\uv"
set "PP_UV_SHA=%PPUV_SHA256%"
set "PP_UV_LOCAL=%PETERPIPER_UV_FILE%"
if defined PP_UV_LOCAL echo         using the copy in "%PP_UV_LOCAL%"
if not defined PP_UV_LOCAL echo         downloading uv, about 15 MB, from %PP_UV_URL%
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell"
"%PS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; try { if ($env:PP_UV_LOCAL) { Copy-Item -LiteralPath $env:PP_UV_LOCAL -Destination $env:PP_UV_FILE -Force } else { try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch {}; Invoke-WebRequest -UseBasicParsing -Uri $env:PP_UV_URL -OutFile $env:PP_UV_FILE } } catch { Write-Host ('  ' + $_.Exception.Message); exit 2 }; $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $env:PP_UV_FILE).Hash; if ($h -ne $env:PP_UV_SHA) { Remove-Item -LiteralPath $env:PP_UV_FILE -Force; Write-Host '  The downloaded file is NOT the published uv release (its SHA-256 differs):'; Write-Host ('  expected ' + $env:PP_UV_SHA.ToLower()); Write-Host ('  got      ' + $h.ToLower()); Write-Host '  It was deleted and nothing was run.'; exit 3 }; Write-Host '        SHA-256 checked: it is the published uv release.'; try { Expand-Archive -LiteralPath $env:PP_UV_FILE -DestinationPath $env:PP_UV_DIR -Force } catch { Write-Host ('  ' + $_.Exception.Message); exit 4 }; Remove-Item -LiteralPath $env:PP_UV_FILE -Force; exit 0" <nul
if errorlevel 1 (set "UVFAIL=1" & exit /b 0)
if not exist "%UVEXE%" (set "UVFAIL=1" & exit /b 0)
call :uvenv
echo         downloading Python %PPUV_PY% (about 25 MB) ...
"%UVEXE%" python install %PPUV_PY% --no-bin --no-registry <nul
if errorlevel 1 (set "UVFAIL=1" & exit /b 0)
call :uvfind
if not defined PY set "UVFAIL=1"
echo.
exit /b 0

rem ---- helper: use the Python started by "%*" if it is 64-bit 3.10 - 3.14
rem      ("call" so that a python.bat shim, e.g. pyenv-win, returns here)
:trypy
call %* --version <nul >nul 2>&1 || exit /b 0
if not defined ANYPY set "ANYPY=%*"
call %* -c "import sys;sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,14) and sys.maxsize>2**32 else 1)" <nul >nul 2>&1 && set "PY=%*"
exit /b 0

rem ---- helper: pip install of the list "%~1" into the private Python. With
rem      app\install_progress.py (Python's own library only, so it runs before
rem      any package is there) pip's output is shown as it comes, plus a "still
rem      working" line whenever pip is quiet for a few seconds. pip's exit code
rem      is passed on unchanged. Without the helper: plain pip, as before.
:pipinstall
if not exist "%APP%\install_progress.py" goto pipplain
"%VPY%" "%APP%\install_progress.py" install "%~1" %PIPOPT%
exit /b %errorlevel%
:pipplain
"%VPY%" -m pip install %PIPOPT% -r "%~1"
exit /b %errorlevel%

rem ---- helper: does every package load? One by one, with a count
rem      ("checking numpy ... OK  (1 of 14)"); exit code 1 if one fails.
:checkpkgs
set "MODS=numpy scipy skimage PIL skimage.registration skimage.segmentation tifffile imagecodecs nd2 dask openpyxl PySide6.QtWidgets pyqtgraph matplotlib"
if not exist "%APP%\install_progress.py" goto checkplain
"%VPY%" "%APP%\install_progress.py" check %MODS%
exit /b %errorlevel%
:checkplain
"%VPY%" -c "import numpy,scipy,skimage,PIL,skimage.registration,skimage.segmentation,tifffile,imagecodecs,nd2,dask,openpyxl,PySide6.QtWidgets,pyqtgraph,matplotlib;print('   all packages OK')"
exit /b %errorlevel%

rem ---- helper: the PeterPiper logo in block characters, the widest that
rem      fits this window (116, 100 or 72 characters; none if narrower).
rem      The files are UTF-16, which 'type' shows as they are, whatever the
rem      window's code page (UTF-8 under chcp 65001 garbled some characters).
:logo
set "COLS="
set "ROWS="
for /f "tokens=2 delims=:" %%W in ('mode con 2^>nul') do call :modenum %%W
if not defined COLS set "COLS=80"
set "ART="
if %COLS% GEQ 74 set "ART=%ASSETS%\logo_72.txt"
if %COLS% GEQ 102 set "ART=%ASSETS%\logo_100.txt"
if %COLS% GEQ 118 set "ART=%ASSETS%\logo_116.txt"
echo.
if not defined ART goto logotext
if not exist "%ART%" goto logotext
type "%ART%"
echo.
exit /b 0
:logotext
echo   PeterPiper %PPVER%
echo.
exit /b 0

rem 'mode con' lists Lines, then Columns: the first number is the height, the
rem second the width (anything that is not a number is passed over)
:modenum
if defined COLS exit /b 0
set "NUM="
set /a "NUM=%~1" 2>nul
if not defined NUM exit /b 0
if %NUM% LEQ 0 exit /b 0
if not defined ROWS (set "ROWS=%NUM%") else set "COLS=%NUM%"
exit /b 0

rem ---- helper: PeterPiper shortcuts with the logo icon (next to this file,
rem      Desktop, Start menu), once per folder: made again only when this
rem      folder has moved (shortcuts_for.txt remembers where they point).
rem      Paths go to PowerShell as environment variables, never as code.
:shortcuts
if defined PETERPIPER_NO_SHORTCUTS exit /b 0
set "PP_BAT=%~f0"
set "PP_DIR=%~dp0"
set "PP_ICO=%ASSETS%\PeterPiper.ico"
if not exist "%PP_ICO%" exit /b 0
set "MADE="
if exist "%HOME_DIR%\shortcuts_for.txt" set /p MADE=<"%HOME_DIR%\shortcuts_for.txt"
if /i "%MADE%"=="%PP_BAT%" exit /b 0
powershell -NoProfile -NonInteractive -Command "$w=New-Object -ComObject WScript.Shell; foreach($d in @($env:PP_DIR,[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){ if($d){ $l=$w.CreateShortcut((Join-Path $d 'PeterPiper.lnk')); $l.TargetPath=$env:PP_BAT; $l.WorkingDirectory=$env:PP_DIR; $l.IconLocation=$env:PP_ICO+',0'; $l.Description='PeterPiper - single-cell fluorescence time courses'; $l.Save() } }" >nul 2>&1
if errorlevel 1 exit /b 0
> "%HOME_DIR%\shortcuts_for.txt" echo %PP_BAT%
echo   A PeterPiper shortcut with the logo is on your Desktop, in the Start
echo   menu and in this folder - use it to start PeterPiper from now on.
echo.
exit /b 0
