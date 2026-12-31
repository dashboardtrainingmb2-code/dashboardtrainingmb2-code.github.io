@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist runtime mkdir runtime
.venv\Scripts\python.exe dong_goi_quyen.py > runtime\dong_goi.txt 2>&1
type runtime\dong_goi.txt
timeout /t 4 >nul
