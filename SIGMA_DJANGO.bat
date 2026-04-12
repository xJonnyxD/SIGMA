@echo off
chcp 65001 >nul 2>&1
title SIGMA-Django

:: ============================================================
:: Django con auto-restart si falla
:: ============================================================

set "PROYECTO=D:\sigma_alcaldia"
set "PYTHON=%PROYECTO%\venv\Scripts\python.exe"

cd /d "%PROYECTO%"

:LOOP
echo [%date% %time%] Iniciando Django...
"%PYTHON%" manage.py runserver 0.0.0.0:8000
echo.
echo [%date% %time%] Django se detuvo. Reiniciando en 3 segundos...
timeout /t 3 /nobreak >nul
goto LOOP
