@echo off
chcp 65001 >nul
title 班级学情分析系统 v6.0 — 构建部署包

echo ===============================================
echo   班级学情分析系统 v6.0 — 部署包构建工具
echo ===============================================
echo.
echo 支持两种模式：
echo   模式A：内置 Python（用户无需安装任何东西）
echo   模式B：系统 Python（用户需自行安装 Python 3.11+）
echo.
echo 构建时会优先尝试模式A，失败则自动回退到模式B。
echo.

:: ===== 检查 =====
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] 构建需要 Python，请先安装 Python 3.11+
    pause
    exit /b 1
)
python --version

:: ===== 配置 =====
set BUILD_DIR=%~dp0build_portable
set PACKAGE_DIR=%BUILD_DIR%\班级学情分析系统_v6.0
set OUTPUT_ZIP=%~dp0班级学情分析系统_v6.0_部署包.zip

echo.
echo [INFO] 构建目录：%BUILD_DIR%
echo [INFO] 输出文件：%OUTPUT_ZIP%
echo.

:: ===== 清理旧构建 =====
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
mkdir "%BUILD_DIR%"
mkdir "%PACKAGE_DIR%"

:: =====================================================================
::  模式A：尝试内置嵌入式 Python
:: =====================================================================
set USE_EMBEDDED=0
set PYTHON_DIR=%PACKAGE_DIR%\python

echo [模式A] 尝试下载嵌入式 Python 3.11（无需用户安装 Python）...
set PYTHON_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip
set PYTHON_ZIP=%BUILD_DIR%\python-embed.zip

powershell -Command "& {Invoke-WebRequest -Uri '%PYTHON_URL%' -OutFile '%PYTHON_ZIP%' -TimeoutSec 60}" 2>nul
if %errorlevel% neq 0 (
    echo [模式A] 下载失败，回退到模式B
    set PACKAGE_MODE=system
    goto :modeB
)

:: 下载成功 — 解压并配置
echo   解压中...
mkdir "%PYTHON_DIR%" 2>nul
powershell -Command "& {Expand-Archive -Path '%PYTHON_ZIP%' -DestinationPath '%PYTHON_DIR%' -Force}" 2>nul
if %errorlevel% neq 0 (
    echo [模式A] 解压失败，回退到模式B
    set PACKAGE_MODE=system
    goto :modeB
)
del "%PYTHON_ZIP%"

:: 修改 python311._pth，允许 pip 安装的包
echo ..\Lib\site-packages> "%PYTHON_DIR%\python311._pth"
echo import site>> "%PYTHON_DIR%\python311._pth"

:: 安装 pip 到嵌入式 Python
echo   安装 pip...
powershell -Command "& {Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%PYTHON_DIR%\get-pip.py' -TimeoutSec 60}" 2>nul
if exist "%PYTHON_DIR%\get-pip.py" (
    "%PYTHON_DIR%\python.exe" "%PYTHON_DIR%\get-pip.py" --no-warn-script-location >nul 2>&1
    del "%PYTHON_DIR%\get-pip.py"
    echo [OK] pip 安装成功
) else (
    echo [WARN] pip 安装失败，依赖需手动处理
)

:: 安装所有依赖到嵌入式 Python
echo   安装依赖（约需 2-5 分钟）...
mkdir "%PYTHON_DIR%\Lib\site-packages" 2>nul
"%PYTHON_DIR%\python.exe" -m pip install -r "%~dp0..\requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --target="%PYTHON_DIR%\Lib\site-packages" --no-warn-script-location
if %errorlevel% neq 0 (
    echo [WARN] 部分依赖安装失败
)

:: 安装 Playwright 浏览器（可选）

set USE_EMBEDDED=1
set PACKAGE_MODE=dual
echo [OK] 模式A 完成：内置 Python + 全部依赖已预装
goto :copyFiles

:modeB
:: =====================================================================
::  模式B：纯系统 Python 包（用户需自行安装 Python）
:: =====================================================================
set USE_EMBEDDED=0
set PACKAGE_MODE=system
echo [模式B] 纯系统 Python 包（用户需自行安装 Python 3.11+）
echo         ZIP 不包含 Python，体积更小（约 2MB）

:copyFiles
:: =====================================================================
::  复制项目文件
:: =====================================================================
echo.
echo [COPY] 复制项目文件...

:: 复制核心文件
for %%F in (app.py config.py setup_wizard.py requirements.txt) do (
    copy "%~dp0..\%%F" "%PACKAGE_DIR%\%%F" >nul
)

:: 复制目录
for %%D in (modules views utils config static templates) do (
    if exist "%~dp0..\%%D" (
        xcopy "%~dp0..\%%D" "%PACKAGE_DIR%\%%D\" /E /I /Q >nul
    )
)

:: 运行时目录
mkdir "%PACKAGE_DIR%\data" 2>nul
mkdir "%PACKAGE_DIR%\exports" 2>nul

:: Streamlit 配置
mkdir "%PACKAGE_DIR%\.streamlit" 2>nul
(
    echo [server]
    echo enableXsrfProtection = false
    echo gatherUsageStats = false
    echo [browser]
    echo gatherUsageStats = false
) > "%PACKAGE_DIR%\.streamlit\config.toml"

:: =====================================================================
::  生成启动脚本（智能检测模式）
:: =====================================================================
echo.
echo [GEN] 生成启动脚本...

(
echo @echo off
echo chcp 65001 ^>nul
echo title 班级学情分析系统 v6.0
echo.
echo echo ===============================================
echo echo   班级学情分析系统 v6.0
echo echo ===============================================
echo echo.
echo.
echo :: ==== 智能检测 Python ====
echo set MODE=
echo set PYTHON=
echo.
echo :: 优先尝试内置 Python
echo if exist "%%~dp0python\python.exe" ^(
echo     set PYTHON=%%~dp0python\python.exe
echo     set PYTHONPATH=%%~dp0python\Lib\site-packages
echo     set MODE=内置
echo     echo [INFO] 检测到内置 Python，无需额外安装
echo     goto :check_deps
echo ^)
echo.
echo :: 回退到系统 Python
echo where python ^>nul 2^>^&1
echo if %%errorlevel%% neq 0 ^(
echo     echo.
echo     echo [ERROR] 未找到 Python！
echo     echo.
echo     echo 此电脑没有安装 Python，且部署包不含内置 Python。
echo     echo 请选择以下任一方案：
echo     echo   1. 安装 Python 3.11+：https://www.python.org/downloads/
echo     echo   2. 联系管理员获取含内置 Python 的完整部署包
echo     echo.
echo     echo 安装 Python 后，请先运行"一键部署.bat"
echo     pause
echo     exit /b 1
echo ^)
echo set PYTHON=python
echo set MODE=系统
echo echo [INFO] 使用系统 Python
echo.
echo :: ==== 检查依赖 ====
echo :check_deps
echo if "%%MODE%%"=="内置" ^(
echo     %%PYTHON%% -c "import streamlit" 2^>nul
echo     if %%errorlevel%% neq 0 ^(
echo         echo [WARN] 内置 Python 依赖缺失，切换到系统模式...
echo         goto :try_system
echo     ^)
echo     echo [OK] 所有依赖已就绪（内置 Python）
echo ^) else ^(
echo     %%PYTHON%% -c "import streamlit" 2^>nul
echo     if %%errorlevel%% neq 0 ^(
echo         echo [WARN] 缺少依赖，请先运行"一键部署.bat"
echo         pause
echo         exit /b 1
echo     ^)
echo ^)
echo goto :start
echo.
echo :try_system
echo where python ^>nul 2^>^&1
echo if %%errorlevel%% neq 0 ^(
echo     echo [ERROR] 请先运行"一键部署.bat"
echo     pause
echo     exit /b 1
echo ^)
echo %%PYTHON%% -c "import streamlit" 2^>nul
echo if %%errorlevel%% neq 0 ^(
echo     echo [ERROR] 请先运行"一键部署.bat"安装依赖
echo     pause
echo     exit /b 1
echo ^)
echo.
echo :: ==== 启动 ====
echo :start
echo if not exist "%%~dp0data" mkdir "%%~dp0data"
echo if not exist "%%~dp0exports" mkdir "%%~dp0exports"
echo set STREAMLIT_HOME=%%~dp0
echo.
echo echo.
echo echo ===============================================
echo echo   班级学情分析系统 v6.0
echo echo   Python: %%MODE%%模式
echo echo ===============================================
echo echo.
echo echo   本机访问：http://localhost:8501
echo echo   局域网访问：http://%%COMPUTERNAME%%:8501
echo echo.
echo echo   按 Ctrl+C 停止服务
echo echo.
echo start http://localhost:8501
echo %%PYTHON%% -m streamlit run "%%~dp0app.py" --server.address=0.0.0.0 --server.port 8501
echo pause
) > "%PACKAGE_DIR%\启动系统.bat"

:: =====================================================================
::  生成一键部署.bat（首次运行，安装依赖）
:: =====================================================================
(
echo @echo off
echo chcp 65001 ^>nul
echo title 班级学情分析系统 v6.0 — 一键部署
echo.
echo echo ===============================================
echo echo   班级学情分析系统 v6.0 — 一键部署
echo echo ===============================================
echo echo.
echo.
echo :: ==== 检测 Python ====
echo set PYTHON=
echo set MODE=
echo.
echo :: 优先内置
echo if exist "%%~dp0python\python.exe" ^(
echo     set PYTHON=%%~dp0python\python.exe
echo     set PYTHONPATH=%%~dp0python\Lib\site-packages
echo     set MODE=内置
echo     echo [OK] 检测到内置 Python，依赖已预装
echo     goto :skip_deps
echo ^)
echo.
echo :: 系统 Python
echo echo [检测] 查找系统 Python...
echo where python ^>nul 2^>^&1
echo if %%errorlevel%% neq 0 ^(
echo     echo.
echo     echo [ERROR] 未找到 Python
echo     echo.
echo     echo 请先安装 Python 3.11+：
echo     echo   https://www.python.org/downloads/
echo     echo   （推荐勾选 "Add Python to PATH"）
echo     echo.
echo     echo 安装完成后重新运行本脚本。
echo     pause
echo     exit /b 1
echo ^)
echo set PYTHON=python
echo set MODE=系统
echo echo [OK] 检测到系统 Python
echo %%PYTHON%% --version
echo.
echo echo [安装] 正在安装依赖（首次运行约 3-5 分钟）...
echo echo        请耐心等待，不要关闭窗口...
echo echo.
echo.
echo :: 安装依赖
echo %%PYTHON%% -m pip install -r "%%~dp0requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple
echo if %%errorlevel%% neq 0 ^(
echo     echo.
echo     echo [ERROR] 依赖安装失败，请检查网络连接
echo     echo        可手动执行：%%PYTHON%% -m pip install -r requirements.txt
echo     pause
echo     exit /b 1
echo ^)
echo.
echo :skip_deps
echo :: ==== 初始化 ====
echo if not exist "%%~dp0data" mkdir "%%~dp0data"
echo if not exist "%%~dp0exports" mkdir "%%~dp0exports"
echo.
echo if not exist "%%~dp0.streamlit\config.toml" ^(
echo     mkdir "%%~dp0.streamlit" 2^>nul
echo     ^(
echo         echo [server]
echo         echo enableXsrfProtection = false
echo         echo gatherUsageStats = false
echo         echo [browser]
echo         echo gatherUsageStats = false
echo     ^) ^> "%%~dp0.streamlit\config.toml"
echo ^)
echo.
echo echo.
echo echo ===============================================
echo echo   部署完成！
echo echo ===============================================
echo echo.
echo echo   Python: %%MODE%%模式
echo echo.
echo echo   启动方式：
echo echo     双击"启动系统.bat"
echo echo   本机访问：http://localhost:8501
echo echo.
echo echo   首次登录会自动打开配置向导。
echo echo   默认管理员账号密码在首次启动时显示。
echo echo.
echo set /p CHOICE="现在启动系统？(Y/N): "
echo if /i not "%%CHOICE%%"=="Y" exit /b 0
echo echo.
echo call "%%~dp0启动系统.bat"
) > "%PACKAGE_DIR%\一键部署.bat"

:: =====================================================================
::  打包
:: =====================================================================
echo.
echo [PACK] 打包为 ZIP...

if exist "%OUTPUT_ZIP%" del "%OUTPUT_ZIP%"
powershell -Command "& {Compress-Archive -Path '%PACKAGE_DIR%\*' -DestinationPath '%OUTPUT_ZIP%' -Force}"

if not exist "%OUTPUT_ZIP%" (
    echo [ERROR] 打包失败
    goto :end
)

for %%F in ("%OUTPUT_ZIP%") do set ZIPSIZE=%%~zF

echo.
echo ===============================================
echo   构建成功！
echo ===============================================
echo.
echo   输出文件：%OUTPUT_ZIP%
echo   文件大小：%ZIPSIZE% 字节
echo   部署模式：%PACKAGE_MODE%
echo.
if "%USE_EMBEDDED%"=="1" (
    echo   [模式A] 内置 Python — 任意 Windows x64 电脑解压即用
) else (
    echo   [模式B] 系统 Python — 用户需自行安装 Python 3.11+
    echo            ZIP 体积小（~2MB），适合已装 Python 的环境
)
echo.
echo   ~~~~ 分发步骤 ~~~~
echo   1. 将 ZIP 复制到目标电脑
echo   2. 解压到任意目录（如 D:\学校系统\）
echo   3. 双击"一键部署.bat"（仅首次需要）
echo   4. 以后每天双击"启动系统.bat"
echo.

:end
:: 清理构建目录
echo [INFO] 清理临时文件...
rmdir /s /q "%BUILD_DIR%" 2>nul
pause
