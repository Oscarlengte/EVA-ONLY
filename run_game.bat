@echo off
chcp 65001 >nul
cd /d "%~dp0"
".venv\Scripts\python.exe" "main.py"
if errorlevel 1 (
    echo.
    echo [ERROR] 游戏异常退出，请查看上方报错信息。
    pause
)
