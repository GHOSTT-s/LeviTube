@echo off
setlocal
cd /d "%~dp0"

if not exist backend\.venv\Scripts\python.exe (
    echo LeviTube is not set up yet. Run setup.bat first.
    exit /b 1
)

echo Starting LeviTube backend on http://127.0.0.1:8765 ...
start "LeviTube Backend" /min cmd /c "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m app.main"

timeout /t 2 /nobreak >nul

echo Launching LeviTube desktop app...
cd desktop
call npm run electron
endlocal
