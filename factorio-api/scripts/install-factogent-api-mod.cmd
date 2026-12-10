@echo off
rem ============================================================
rem  factogent-api mod installer -- Windows wrapper
rem
rem  Double-click this file, or run it from cmd/PowerShell:
rem
rem    install-factogent-api-mod.cmd
rem    install-factogent-api-mod.cmd -Version 0.3.21 -Force
rem
rem  Installs the latest factogent-api release into the
rem  Factorio mods folder (override with -ModsDir). See the
rem  .ps1 comment-based help for all options.
rem
rem  Why the wrapper: Windows PowerShell's default execution
rem  policy blocks .ps1 files ("running scripts is disabled on
rem  this system"). Launching with -ExecutionPolicy Bypass
rem  works around it without changing machine settings.
rem ============================================================

setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-factogent-api-mod.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Installer failed (exit code %RC%). 1>&2
pause
exit /b %RC%
