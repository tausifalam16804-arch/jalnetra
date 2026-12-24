@echo off
title JalNetra - Smart Ghost-Water Control Room
cd /d "%~dp0"

set "PY=C:\Users\HP\AppData\Local\Python\bin\python.exe"
if not exist "%PY%" (
    where python >nul 2>nul && set "PY=python" || set "PY=py"
)

if not exist "data\jalnetra.db" (
    echo [JalNetra] Building SQLite database and exporting Power BI CSVs...
    "%PY%" scripts\build_database.py
)

echo [JalNetra] Starting Control Room at http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
"%PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
