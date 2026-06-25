@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ============================================
echo   班级学情分析系统 - 分发前清理工具
echo   清理所有运行时数据，准备复制到新电脑
echo ============================================
echo.
echo 即将清理以下内容：
echo   - 数据库 (school.db) - 含学生成绩数据
echo   - 用户配置 (user_settings.json)
echo   - 日志文件
echo   - Python 缓存 (__pycache__)
echo   - 虚拟环境 (venv) - 新电脑需重建
echo.
set /p CONFIRM="确认清理? (Y/N): "
if /i not "%CONFIRM%"=="Y" (
    echo 已取消。
    pause
    exit /b 0
)

cd /d "%~dp0"

echo.
echo [1/5] 清理数据库...
if exist "data\school.db" (
    del /f /q "data\school.db" 2>nul
    echo   已删除 school.db
) else (
    echo   school.db 不存在，跳过
)

echo [2/5] 清理用户数据和配置...
if exist "data\user_settings.json"     del /f /q "data\user_settings.json" 2>nul
if exist "data\system_settings.yaml"   del /f /q "data\system_settings.yaml" 2>nul
if exist "data\first_run_password.txt" del /f /q "data\first_run_password.txt" 2>nul
echo   已清理用户配置

echo [3/5] 清理日志和导出文件...
if exist "data\logs" (
    del /f /q "data\logs\*.log" 2>nul
    echo   已清理日志
) else (
    echo   日志目录不存在，跳过
)
if exist "data\exports" (
    del /f /q "data\exports\*.*" 2>nul
    echo   已清理导出文件
)

echo [4/5] 清理 Python 缓存...
for /d /r . %%d in (__pycache__) do (
    if exist "%%d" rmdir /s /q "%%d" 2>nul
)
echo   已清理所有 __pycache__

echo [5/5] 清理虚拟环境 (新电脑将重建)...
if exist "venv" (
    rmdir /s /q "venv" 2>nul
    if exist "venv" (
        echo   删除失败！请手动删除 venv 文件夹
    ) else (
        echo   已删除 venv
    )
) else (
    echo   venv 不存在，跳过
)

echo.
echo ============================================
echo   清理完成！
echo   现在可以将整个文件夹复制到新电脑。
echo   新电脑上双击「启动系统.bat」即可自动部署。
echo ============================================
pause
