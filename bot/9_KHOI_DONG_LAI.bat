@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist runtime mkdir runtime
title Khoi dong lai bot
taskkill /F /T /FI "IMAGENAME eq cmd.exe" /FI "WINDOWTITLE eq MB2_Bot*" >nul 2>&1
.venv\Scripts\python.exe -m pip install -q -r requirements.lock.txt
echo 1 > runtime\khoi_dong_lai.txt
timeout /t 8 /nobreak >nul
start "" .venv\Scripts\pythonw.exe giu_bot.py
timeout /t 3 >nul
exit
