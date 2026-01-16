@echo off
chcp 65001 >nul
echo ========================================
echo Python 3.12 依赖安装脚本
echo ========================================
echo.

echo [1/4] 正在安装基础依赖包...
pip install numpy>=1.26.0 scipy>=1.11.4 PyQt5>=5.15.9 matplotlib>=3.7.2
if %errorlevel% neq 0 (
    echo 错误: 基础依赖安装失败
    pause
    exit /b 1
)

echo.
echo [2/4] 正在安装 pipwin...
pip install pipwin
if %errorlevel% neq 0 (
    echo 警告: pipwin 安装失败，将尝试直接安装 PyAudio
    goto :install_pyaudio_direct
)

echo.
echo [3/4] 正在使用 pipwin 安装 PyAudio...
pipwin install pyaudio
if %errorlevel% equ 0 (
    goto :verify
)

:install_pyaudio_direct
echo.
echo [3/4] 正在直接安装 PyAudio...
pip install pyaudio
if %errorlevel% neq 0 (
    echo.
    echo ========================================
    echo PyAudio 安装失败！
    echo ========================================
    echo 请尝试以下方法之一：
    echo 1. 从 https://www.lfd.uci.edu/~gohlke/pythonlibs/#pyaudio 下载 wheel 文件手动安装
    echo 2. 使用 conda: conda install pyaudio
    echo 3. 使用 Python 3.11 运行项目
    echo.
    pause
    exit /b 1
)

:verify
echo.
echo [4/4] 正在验证安装...
python -c "import pyaudio, numpy, scipy, PyQt5, matplotlib; print('✓ 所有依赖已成功安装！')"
if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo 安装成功！
    echo ========================================
    echo 现在可以运行项目了：
    echo   python server.py  (启动服务器)
    echo   python client.py  (启动客户端)
    echo.
) else (
    echo.
    echo ========================================
    echo 验证失败！请检查错误信息
    echo ========================================
)

pause



