@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
if not exist .env copy .env.example .env >nul
start "" "https://open-dev.dingtalk.com/fe/ai#/app/4ebe19b7-b5bb-4d1a-b08d-1c7e81cb8f1b"
notepad .env
