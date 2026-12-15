@echo off
cd /d "%~dp0"
uv sync --frozen --no-dev --inexact
if errorlevel 1 (
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m wxq_notify
