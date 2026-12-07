@echo off
rem Daily run used by the Windows scheduled task (see scripts\register_task.ps1).
setlocal
cd /d "%~dp0.."
rem UTF-8 so job titles with any accent are logged correctly
set PYTHONUTF8=1
if not exist logs mkdir logs
echo ==== %date% %time% ==== >> "logs\monitor.log"
".venv\Scripts\python.exe" main.py --mode monitor >> "logs\monitor.log" 2>&1
exit /b %errorlevel%
