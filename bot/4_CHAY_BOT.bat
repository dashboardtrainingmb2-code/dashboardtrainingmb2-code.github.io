@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
if not exist .venv\Scripts\python.exe (
echo Chua cai dat. Hay chay 1_CAI_DAT.bat truoc.
pause
exit /b 1
)
title MB2_Bot
.venv\Scripts\python.exe app_stream.py
pause
