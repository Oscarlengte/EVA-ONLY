@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py"
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" "main.py"
    exit /b 0
)

echo [ERROR] 未找到内置 Python 运行环境 (.venv)，尝试使用系统 Python 启动...
python main.py
if errorlevel 1 (
    echo.
    echo 游戏启动失败，请确认已安装 Python 与依赖（pip install -r requirements.txt）。
    pause
)
