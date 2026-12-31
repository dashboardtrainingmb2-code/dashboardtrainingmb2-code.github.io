@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MB2_Bot.bat" 2>nul
echo Da tat tu chay. Muon tat bot dang chay: 10_TAT_BOT.bat
pause
