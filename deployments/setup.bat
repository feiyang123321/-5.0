@echo off
chcp 65001 >nul
title Class Analysis System v5.0 - Setup

cd /d "%~dp0"

echo ===============================================
echo   Class Analysis System v5.0 - Setup
echo ===============================================
echo.

:: ===== 1. Check Python =====
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.11-3.13
    echo Download: https://www.python.org/downloads/
    echo Remember to check [Add Python to PATH]
    pause
    exit /b 1
)

echo [INFO] Python detected:
python --version

:: ===== 2. Create venv =====
if not exist "venv\Scripts\python.exe" (
    echo [INFO] Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create venv
        pause
        exit /b 1
    )
) else (
    echo [INFO] Virtual environment already exists
)

:: ===== 3. Install dependencies =====
echo [INFO] Upgrading pip...
venv\Scripts\python.exe -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple

echo [INFO] Installing dependencies (3-5 min)...
venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --upgrade
if errorlevel 1 (
    echo [ERROR] Dependency installation failed
    pause
    exit /b 1
)

:: ===== 5. Init data dirs =====
if not exist "data" mkdir data
if not exist "exports" mkdir exports
if not exist "data\logs" mkdir data\logs

echo.
echo [SUCCESS] Setup complete!
echo.
echo To start: double-click Start-System.bat
echo Or: venv\Scripts\python.exe -m streamlit run app.py
pause
