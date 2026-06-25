@echo off
chcp 65001 >nul
title Class Analysis System v5.0 - Quick Deploy

cd /d "%~dp0"

echo ===============================================
echo   Class Analysis System v5.0 - Quick Deploy
echo ===============================================
echo.
echo This script creates an isolated environment.
echo Requires Python 3.11-3.13 on Windows.
echo.

:: ===== 1. Check Python =====
echo [1/4] Checking Python...
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found
    echo Please install Python 3.11-3.13: https://www.python.org/downloads/
    echo Remember to check [Add Python to PATH]
    pause
    exit /b 1
)
python --version
echo [OK] Python ready

:: ===== 2. Create venv =====
echo.
echo [2/4] Creating virtual environment...
if not exist "venv\Scripts\python.exe" (
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create venv
        pause
        exit /b 1
    )
    echo [OK] Virtual environment created
) else (
    echo [OK] Virtual environment already exists
)

:: ===== 3. Install dependencies =====
echo.
echo [3/4] Installing dependencies (3-5 min)...
venv\Scripts\python.exe -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --upgrade
if %errorlevel% neq 0 (
    echo [ERROR] Dependency installation failed
    pause
    exit /b 1
)

:: ===== 4. Init data =====
echo.
echo [4/4] Initializing data directories...
if not exist "data" mkdir "data"
if not exist "exports" mkdir "exports"
if not exist ".streamlit" mkdir ".streamlit"
if not exist ".streamlit\config.toml" (
    (
        echo [server]
        echo enableXsrfProtection = false
        echo gatherUsageStats = false
        echo [browser]
        echo gatherUsageStats = false
    ) > ".streamlit\config.toml"
)

echo.
echo ===============================================
echo   Setup Complete!
echo ===============================================
echo.
echo   To start: double-click Start-System.bat
echo   Browser:  http://localhost:8501
echo   LAN:      http://%COMPUTERNAME%:8501
echo.
echo   First login: admin (password in data\first_run_password.txt)
echo.
echo   Start now?
choice /c YN /n /m "Choose (Y/N): "
if %errorlevel% equ 2 exit /b 0

echo.
echo [INFO] Starting...
set STREAMLIT_HOME=%~dp0
start http://localhost:8501
venv\Scripts\python.exe -m streamlit run app.py --server.port 8501
pause
