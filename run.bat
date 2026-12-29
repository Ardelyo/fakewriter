@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo First run: setting up...
    python -m venv .venv || goto :fail
    .venv\Scripts\python -m pip install -q -r requirements.txt || goto :fail
)
start "" .venv\Scripts\pythonw.exe main.py
exit /b 0
:fail
echo Setup failed. Python 3.10 or newer is needed.
pause
exit /b 1
