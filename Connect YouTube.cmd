@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m video_worker.connect_youtube
if errorlevel 1 pause
