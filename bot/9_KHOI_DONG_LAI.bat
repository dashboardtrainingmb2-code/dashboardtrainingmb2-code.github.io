@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist runtime mkdir runtime
title Khoi dong lai bot
taskkill /F /T /FI "IMAGENAME eq cmd.exe" /FI "WINDOWTITLE eq MB2_Bot*" >nul 2>&1
timeout /t 3 /nobreak >nul
.venv\Scripts\python.exe -m pip install -q -r requirements.lock.txt
start "MB2_Bot" /min "%~dp0chay_nen.bat"
timeout /t 3 >nul
