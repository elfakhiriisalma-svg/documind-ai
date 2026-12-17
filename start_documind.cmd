@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The project's Python environment is missing. Follow README.md setup first.
    pause
    exit /b 1
)
echo Starting DocuMind AI with its Python queue worker. Open http://127.0.0.1:8000 when ready.
echo Keep this window open. Ctrl+C stops the application services.
".venv\Scripts\python.exe" -m scripts.local_stack
if errorlevel 1 (
    echo Startup failed. See the message above and data\startup.log.
    pause
    exit /b 1
)
