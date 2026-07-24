@echo off
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo 启动失败。请先运行 install_deps.bat 安装依赖。
    pause
)
