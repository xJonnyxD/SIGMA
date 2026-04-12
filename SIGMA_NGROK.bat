@echo off
chcp 65001 >nul 2>&1
title SIGMA-ngrok

:: ============================================================
:: ngrok con auto-reconexión si se pierde internet
:: ============================================================

set "NGROK=C:\Users\Jonny Yanes\AppData\Local\Microsoft\WinGet\Packages\Ngrok.Ngrok_Microsoft.Winget.Source_8wekyb3d8bbwe\ngrok.exe"

:LOOP
echo [%date% %time%] Iniciando tunel ngrok...
echo.
echo  Conectando... La URL publica aparecera abajo.
echo  Dashboard: http://localhost:4040
echo  ─────────────────────────────────────────────
echo.

"%NGROK%" http 8000 --log=stdout

echo.
echo [%date% %time%] ngrok se desconecto. Verificando internet...

:CHECK_NET
ping -n 1 8.8.8.8 >nul 2>&1
if %errorlevel% neq 0 (
    echo     Sin internet... reintentando en 5 segundos...
    timeout /t 5 /nobreak >nul
    goto CHECK_NET
)

echo     Internet disponible. Reconectando ngrok en 3 segundos...
timeout /t 3 /nobreak >nul
goto LOOP
