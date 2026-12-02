@echo off
REM Local install for this folder only. Keep this BAT ASCII for legacy Windows cmd.exe.
REM A personal KotAn archive already contains one-time access; no manual code or name.
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
REM Leave the batch context before setup removes this launcher. CMD expands its paths and arguments first.
(goto) 2>nul & powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -Local %* & call set "SETUP_EXIT=%%ERRORLEVEL%%" & popd & echo. & pause & call cmd /d /c exit %%SETUP_EXIT%%
