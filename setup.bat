@echo off
setlocal enabledelayedexpansion

echo === LeviTube Windows Setup ===
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is required and was not found on PATH.
    exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js 18+ is required and was not found on PATH.
    exit /b 1
)

echo [1/3] Setting up Python backend virtual environment...
cd backend
if not exist .venv (
    python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install Python backend dependencies.
    exit /b 1
)
cd ..

echo [2/3] Installing desktop dependencies...
cd desktop
call npm install
if errorlevel 1 (
    echo [ERROR] Failed to install desktop dependencies.
    exit /b 1
)

echo [3/3] Building desktop application...
call npm run build
if errorlevel 1 (
    echo [ERROR] Failed to build desktop application.
    exit /b 1
)
cd ..

echo.
echo === LeviTube setup complete! Run start.bat to launch. ===
endlocal
