@echo off
rem Starts the Melopee app without a console window.
rem Put a shortcut to this file in shell:startup to run it at login.
cd /d "%~dp0"
rem Melopee.exe is pythonw.exe under the app's own name (the app creates it on its first start)
if exist ".venv\Scripts\Melopee.exe" (
  start "" ".venv\Scripts\Melopee.exe" -m melopee %*
) else (
  start "" ".venv\Scripts\pythonw.exe" -m melopee %*
)
