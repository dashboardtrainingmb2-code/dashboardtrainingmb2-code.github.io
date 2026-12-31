@echo off
cd /d "%~dp0"
if not exist runtime mkdir runtime
echo 1 > runtime\dung.txt
echo Dang tat bot, cho 10 giay...
timeout /t 10 /nobreak >nul
if exist runtime\dung.txt (echo Bot khong chay tu truoc.) else (echo Da tat bot. Mo lai bang 9_KHOI_DONG_LAI.bat)
pause
