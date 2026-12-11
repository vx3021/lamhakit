@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo [WAppDesk] Python 3.10+ is required. Install it from https://www.python.org/downloads/
    echo            and tick "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo [WAppDesk] Setup complete. Run run.bat to start the app.
pause
