@echo off
setlocal
set PS1_PATH=%~dp0run_ptos.ps1
set PS1_NEW=%PS1_PATH%.new
set PS1_URL=https://raw.githubusercontent.com/godwinburby/ptos/main/run_ptos.ps1

rem Inside a git clone, git owns run_ptos.ps1: the launcher pulls its own
rem update on every run, and overwriting a tracked file both dirties the
rem working tree (GitHub serves LF; this repo checks *.ps1 out as CRLF) and
rem can destroy a local launcher fix being tested. Bootstrap the file only
rem when there is no clone to keep it current. No trailing slash: "exist"
rem then matches a worktree's .git file as well as a clone's directory.
if exist "%~dp0.git" goto launch

rem Without a clone there is no git pull to deliver a new launcher, and the
rem old bootstrap downloaded run_ptos.ps1 only when missing, so a .bat-only
rem user kept a stale launcher forever -- and a launcher fix could never
rem arrive for a launcher that died before its own update check. Download to
rem a side file first so an offline launch keeps the working copy.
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
