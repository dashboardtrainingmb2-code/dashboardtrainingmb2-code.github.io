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
set F=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MB2_Bot.bat
> "%F%" echo @start "MB2_Bot" /min "%~dp0chay_nen.bat"
if not exist "%F%" (
echo Khong bat duoc tu chay.
pause
exit /b 1
)
echo Da bat. Bot se tu chay moi khi dang nhap Windows.
pause
