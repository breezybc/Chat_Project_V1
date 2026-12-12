@echo off
rem Starts the story engine's web chat and opens it in your browser (Dec 11).
rem Keep this window open while you play; close it to stop the server.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" web\server.py %*
) else (
    python web\server.py %*
)
pause
