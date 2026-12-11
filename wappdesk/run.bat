@echo off
setlocal
cd /d "%~dp0"
if not exist .venv (
    echo [WAppDesk] First run detected - running setup...
    call setup.bat
)
call .venv\Scripts\activate.bat
python -m app.main
if errorlevel 1 pause
