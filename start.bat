@echo off
rem Skaner gieldowy - serwer na 127.0.0.1:8010 + okno aplikacji (albo przegladarka: start.bat --przegladarka)
cd /d "%~dp0"
title Skaner gieldowy
if not exist ".venv\Scripts\python.exe" (
    echo Brak srodowiska .venv. Instrukcja instalacji: README.md
    pause
    exit /b 1
)
".venv\Scripts\python.exe" app.py %*
if errorlevel 1 pause
