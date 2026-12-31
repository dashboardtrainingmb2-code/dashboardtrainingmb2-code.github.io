@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
set PY=py -3
py -3 --version >nul 2>&1 || set PY=python
%PY% -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1
if errorlevel 1 (
echo May chua co Python 3.11 tro len.
echo Tai ban 3.13 tai https://www.python.org/downloads/ va tich "Add python.exe to PATH".
pause
exit /b 1
)
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
if errorlevel 1 goto loi
.venv\Scripts\python.exe -m pip check
if errorlevel 1 goto loi
if not exist .env copy .env.example .env >nul
if not exist config.json copy config.example.json config.json >nul
.venv\Scripts\python.exe thiet_lap.py
if errorlevel 1 (
pause
exit /b 1
)
title MB2_Bot
.venv\Scripts\python.exe app_stream.py
pause
exit /b 0
:loi
echo.
echo CAI DAT LOI. Chup man hinh nay gui lai cho Claude.
pause
exit /b 1
