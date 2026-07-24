@echo off
cd /d "%~dp0"
echo ====================================
echo   AutoSaveArtist - 安装依赖
echo ====================================
echo.
pip --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 pip，请确保已安装 Python 并添加到 PATH。
    pause
    exit /b 1
)
echo [1/2] 升级 pip...
python -m pip install --upgrade pip --quiet
echo [2/2] 安装依赖...
pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [错误] 部分依赖安装失败，请检查网络连接后重试。
    pause
    exit /b 1
)
echo.
echo ====================================
echo   安装完成！运行 run.bat 启动程序
echo ====================================
pause
