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
.venv\Scripts\python.exe probe_private.py
echo.
echo Dat khi thay: token_ready true
pause
