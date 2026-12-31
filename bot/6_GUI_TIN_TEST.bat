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
echo Gui MOT tin Test toi TEST_STAFF_ID trong file .env.
choice /c CK /m "Gui ngay"
if errorlevel 2 exit /b 0
.venv\Scripts\python.exe probe_private.py --send-test
echo.
echo Dat khi thay: accepted 1
pause
