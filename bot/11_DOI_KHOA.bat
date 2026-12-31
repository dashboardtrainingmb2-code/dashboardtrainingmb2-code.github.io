@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
title Doi khoa bot
.venv\Scripts\python.exe doi_khoa.py
timeout /t 15
exit
