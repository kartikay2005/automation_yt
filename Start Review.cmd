@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m video_worker.phase3 --open
if errorlevel 1 pause
