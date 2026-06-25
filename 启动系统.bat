@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title Class Analysis System v5.0

cd /d "%~dp0"

echo ============================================
echo   Class Analysis System v5.0
echo ============================================
echo.

:: ===== 1. Find Python =====
echo [1/4] Searching for Python...

set PYTHON_EXE=

:: Try python (most common)
python --version >nul 2>&1
if not errorlevel 1 (
    set PYTHON_EXE=python
    goto :found_python
)

:: Try py -3 (Windows Python launcher)
py -3 --version >nul 2>&1
if not errorlevel 1 (
    set PYTHON_EXE=py -3
    goto :found_python
)

:: Try py
py --version >nul 2>&1
if not errorlevel 1 (
    set PYTHON_EXE=py
    goto :found_python
)

:: Check common install paths (multiple locations, multiple versions)
set PYTHON_VERSIONS=311 312 313 314

:: System drive (e.g. C:\Python311)
for %%v in (%PYTHON_VERSIONS%) do (
    if exist "%SystemDrive%\Python%%v\python.exe" (
        set PYTHON_EXE=%SystemDrive%\Python%%v\python.exe
        goto :found_python
    )
)

:: Program Files
if defined ProgramFiles (
    for %%v in (%PYTHON_VERSIONS%) do (
        if exist "%ProgramFiles%\Python%%v\python.exe" (
            set PYTHON_EXE=%ProgramFiles%\Python%%v\python.exe
            goto :found_python
        )
    )
)

:: Program Files (x86)
if defined ProgramFiles(x86) (
    for %%v in (%PYTHON_VERSIONS%) do (
        if exist "%ProgramFiles(x86)%\Python%%v\python.exe" (
            set PYTHON_EXE=%ProgramFiles(x86)%\Python%%v\python.exe
            goto :found_python
        )
    )
)

:: User install (%LOCALAPPDATA%)
for %%v in (%PYTHON_VERSIONS%) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" (
        set PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe
        goto :found_python
    )
)
goto :no_python

:found_python
"%PYTHON_EXE%" --version
echo [OK] Python found
echo.

:: ===== 2. Setup venv =====
echo [2/4] Checking virtual environment...

:: Check multiple venv locations (new → old)
set VENV_PYTHON=
for %%d in (venv_new venv_fresh venv_tmp venv) do (
    if exist "%%d\Scripts\python.exe" (
        "%%d\Scripts\python.exe" -c "import sys; print(sys.version)" >nul 2>&1
        if not errorlevel 1 (
            set "VENV_PYTHON=%%d\Scripts\python.exe"
            echo [OK] Virtual environment OK (%%d^)
            goto :check_deps
        )
    )
)

:: No working venv found, create new one
:remove_venv
echo [WARN] Creating fresh virtual environment...

:: Try multiple backup venv names
for %%n in (venv_new venv_fresh venv_tmp) do (
    if not exist "%%n\Scripts\python.exe" (
        "%PYTHON_EXE%" -m venv "%%n" --without-pip
        if not errorlevel 1 (
            set "VENV_PYTHON=%%n\Scripts\python.exe"
            echo [OK] Created %%n
            goto :ensure_pip
        )
        :: Clean up failed attempt
        rmdir /s /q "%%n" 2>nul
    )
)
echo [ERROR] Cannot create virtual environment.
goto :pause_and_exit

:ensure_pip
echo [INFO] Installing pip...
"%VENV_PYTHON%" -m ensurepip --upgrade --default-pip
if errorlevel 1 (
    echo [WARN] pip install failed, trying alternative...
    "%PYTHON_EXE%" -c "import urllib.request; urllib.request.urlretrieve('https://bootstrap.pypa.io/get-pip.py','%TEMP%\get-pip.py')" 2>nul
    if exist "%TEMP%\get-pip.py" "%VENV_PYTHON%" "%TEMP%\get-pip.py" --no-setuptools --no-wheel 2>nul
)
goto :check_deps

:: ===== 3. Check / install dependencies =====
:check_deps
echo [3/4] Checking dependencies...

"%VENV_PYTHON%" -c "import streamlit" >nul 2>&1
if not errorlevel 1 (
    echo [OK] Dependencies OK
    echo.
    goto :start
)

:install_deps
echo.
echo ============================================
echo   Installing dependencies...
echo   This may take 3-5 minutes on first run.
echo   Please wait...
echo ============================================
echo.

set PYTHONUTF8=1
"%VENV_PYTHON%" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 (
    echo.
    echo [WARN] Tsinghua mirror failed, trying default source...
    "%VENV_PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERROR] Dependency installation failed.
        echo Please check your network and try again.
        echo.
        echo Manual fix:
        echo   1. Open CMD in: %~dp0
        echo   2. Delete broken venv/venv_alt folder if exists
        echo   3. Run: %PYTHON_EXE% -m venv venv
        echo   4. Run: venv\Scripts\python.exe -m pip install -r requirements.txt
        goto :pause_and_exit
    )
)
set PYTHONUTF8=

echo.
echo [OK] All dependencies installed
echo.

:: ===== 4. Start =====
:start
echo [4/4] Starting system...
echo.
echo ============================================
echo   Browser: http://localhost:8501
echo   LAN:     http://%COMPUTERNAME%:8501
echo   Press Ctrl+C to stop
echo ============================================
echo.

set STREAMLIT_HOME=%~dp0

:: 延迟打开浏览器，等 Streamlit 启动完成后再打开（轮询检测端口）
start /b powershell -WindowStyle Hidden -Command "$i=0; while($i++ -lt 30) { try { (New-Object Net.Sockets.TcpClient('localhost',8501)).Close(); start 'http://localhost:8501'; exit } catch { Start-Sleep 2 } }; start 'http://localhost:8501'"

"%VENV_PYTHON%" -m streamlit run app.py --server.headless true --server.address=0.0.0.0 --server.port=8501

echo.
echo System stopped.
goto :pause_and_exit

:: ===== Error: no Python - try offline installer, then online =====
:no_python
echo.
echo Python not found on this computer.
echo.

set "PY_OFFLINE=offline\python-3.11.9-amd64.exe"

:: Try offline installer
if exist "%PY_OFFLINE%" goto :install_offline_python

:: No offline package, download online
goto :download_python_online


:install_offline_python
echo ============================================
echo   Installing Python from offline package...
echo ============================================
echo.
echo This will take 1-2 minutes. Please wait...
echo.
"%PY_OFFLINE%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_pip=1 Include_launcher=0
if errorlevel 1 (
    echo [WARN] Offline installation failed, trying online...
    echo.
    goto :download_python_online
)
echo [OK] Python 3.11 installed from offline package
goto :locate_python_after_install


:download_python_online
echo ============================================
echo   Downloading Python 3.11.9 (~26MB)...
echo ============================================
echo.
echo Please wait, do NOT close this window...
echo.

set "PY_DL_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"

:: Use PowerShell to download
powershell -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -Uri '%PY_DL_URL%' -OutFile '%PY_OFFLINE%' -UseBasicParsing -TimeoutSec 120; if (Test-Path '%PY_OFFLINE%') { $s=(Get-Item '%PY_OFFLINE%').Length; Write-Host ('OK: '+[math]::Round($s/1MB,1)+' MB') } else { Write-Host 'FAIL: File not saved' } } catch { Write-Host 'FAIL: '+$_.Exception.Message }" 2>&1
echo.

if not exist "%PY_OFFLINE%" (
    echo [FAIL] Could not download Python installer.
    echo.
    echo Check your internet connection, or manually install Python 3.11:
    echo   https://www.python.org/downloads/
    echo.
    goto :pause_and_exit
)

echo [OK] Download complete
echo.

:: Install the downloaded package
echo Installing Python 3.11...
"%PY_OFFLINE%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_pip=1 Include_launcher=0
if errorlevel 1 goto :python_install_failed
echo [OK] Python 3.11 installed from online download


:locate_python_after_install
echo.
echo Locating Python...

:: Refresh PATH for this session
set "PATH=%LOCALAPPDATA%\Programs\Python\Python311;%LOCALAPPDATA%\Programs\Python\Python311\Scripts;%PATH%"

:: Try multiple Python versions in multiple install locations
set PY_VER_LIST=311 312 313 314
for %%v in (%PY_VER_LIST%) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" (
        set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
        echo [OK] Found at %LOCALAPPDATA%\Programs\Python\Python%%v
        goto :found_python
    )
    if exist "%SystemDrive%\Python%%v\python.exe" (
        set "PYTHON_EXE=%SystemDrive%\Python%%v\python.exe"
        echo [OK] Found at %SystemDrive%\Python%%v
        goto :found_python
    )
    if defined ProgramFiles (
        if exist "%ProgramFiles%\Python%%v\python.exe" (
            set "PYTHON_EXE=%ProgramFiles%\Python%%v\python.exe"
            echo [OK] Found at %ProgramFiles%\Python%%v
            goto :found_python
        )
    )
)
:: Try PATH
python --version >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_EXE=python"
    echo [OK] Found in PATH
    goto :found_python
)


:python_install_failed
echo.
echo ============================================
echo   [ERROR] Python installation failed!
echo ============================================
echo.
echo Please manually install Python 3.11 or newer:
echo   https://www.python.org/downloads/
echo.
echo IMPORTANT: Check [Add Python to PATH] during installation!
echo.
echo After installing, double-click 启动系统.bat again.
echo.
goto :pause_and_exit

:: ===== Pause and exit =====
:pause_and_exit
echo.
pause
exit /b 1
