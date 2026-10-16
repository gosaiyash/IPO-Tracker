@echo off
REM =========================================================================
REM IPO Tracker — Windows Startup Script
REM Binds strictly to loopback (127.0.0.1:8000) for personal local security.
REM =========================================================================

REM Set default port if not specified
if "%PORT%"=="" set PORT=8090

echo ============================================================
echo Starting Personal IPO Allotment Tracker...
echo Host: http://127.0.0.1:%PORT% (Loopback only)
echo ============================================================

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.10+ from python.org.
    pause
    exit /b 1
)

REM Activate virtual environment if one exists in .venv or venv
if exist ".venv\Scripts\activate.bat" (
    echo Activating .venv virtual environment...
    call .venv\Scripts\activate.bat
) else if exist "venv\Scripts\activate.bat" (
    echo Activating venv virtual environment...
    call venv\Scripts\activate.bat
)

REM Ensure data directory exists
if not exist "data" mkdir data

REM Free port if an old/lingering instance is still listening
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    echo [NOTICE] Port %PORT% is currently held by PID %%a. Freeing port...
    taskkill /F /PID %%a >nul 2>&1
)

REM Run uvicorn bound exclusively to 127.0.0.1 on %PORT%
echo Launching local server on http://127.0.0.1:%PORT% ...
python -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% --log-level info

pause
