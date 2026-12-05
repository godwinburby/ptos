@echo off
setlocal
set PS1_PATH=%~dp0run_ptos.ps1
set PS1_NEW=%PS1_PATH%.new
set PS1_URL=https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos.ps1

rem Refresh the launcher on every run. Previously run_ptos.ps1 was downloaded
rem only when missing, so a .bat-only user kept a stale launcher forever -- and
rem a launcher fix could never arrive for a launcher that died before its own
rem update check. Download to a side file first so an offline launch keeps the
rem working copy.
echo Refreshing PTOS launcher...
if exist "%PS1_NEW%" del "%PS1_NEW%" >nul 2>&1
curl.exe -fsSL --ssl-no-revoke -o "%PS1_NEW%" "%PS1_URL%"
if errorlevel 1 goto refresh_failed

set PS1_SIZE=0
for %%A in ("%PS1_NEW%") do set PS1_SIZE=%%~zA
if "%PS1_SIZE%"=="0" goto refresh_failed

move /y "%PS1_NEW%" "%PS1_PATH%" >nul
if errorlevel 1 goto refresh_failed
goto launch

:refresh_failed
if exist "%PS1_NEW%" del "%PS1_NEW%" >nul 2>&1
if not exist "%PS1_PATH%" (
    echo ERROR: Could not download launcher. Check your internet connection.
    pause
    exit /b 1
)
echo Could not refresh launcher - using the saved copy.

:launch
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1_PATH%"
if errorlevel 1 pause
