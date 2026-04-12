@echo off
chcp 65001 >nul 2>&1
title SIGMA-Cloudflare

:: ============================================================
:: Cloudflare Tunnel con auto-reconexión
:: ============================================================
:: - Crea un túnel rápido (sin cuenta Cloudflare)
:: - URL tipo: https://xxxx-xxxx.trycloudflare.com
:: - Si pierde internet, reintenta automáticamente
:: - Guarda la URL en cloudflare_url.txt para el script principal
:: ============================================================

set "PROYECTO=D:\sigma_alcaldia"
set "CF_URL_FILE=%PROYECTO%\cloudflare_url.txt"
set "CF_LOG=%PROYECTO%\cloudflare_log.txt"

:LOOP
echo [%date% %time%] Iniciando Cloudflare Tunnel...
echo.

:: Limpiar archivos anteriores
if exist "%CF_URL_FILE%" del "%CF_URL_FILE%"
if exist "%CF_LOG%" del "%CF_LOG%"

:: Ejecutar cloudflared en background y capturar logs
:: cloudflared imprime la URL en stderr, así que redirigimos
start /b "" cloudflared tunnel --url http://localhost:8000 2>"%CF_LOG%"

:: Esperar a que aparezca la URL en los logs
set "INTENTOS=0"
:BUSCAR_URL
timeout /t 2 /nobreak >nul
set /a INTENTOS+=1

:: Buscar la URL trycloudflare.com en el log
for /f "tokens=*" %%u in ('findstr /i "trycloudflare.com" "%CF_LOG%" 2^>nul') do (
    :: Extraer solo la URL https://
    for /f "tokens=1,2,3,4,5 delims= " %%a in ("%%u") do (
        echo %%a| findstr /i "https://" >nul && (echo %%a>"%CF_URL_FILE%") || (
        echo %%b| findstr /i "https://" >nul && (echo %%b>"%CF_URL_FILE%") || (
        echo %%c| findstr /i "https://" >nul && (echo %%c>"%CF_URL_FILE%") || (
        echo %%d| findstr /i "https://" >nul && (echo %%d>"%CF_URL_FILE%") || (
        echo %%e| findstr /i "https://" >nul && (echo %%e>"%CF_URL_FILE%")
        ))))
    )
)

if exist "%CF_URL_FILE%" (
    set /p CF_URL=<"%CF_URL_FILE%"
    echo  ═══════════════════════════════════════════════════
    echo.
    echo   ✓  TUNEL ACTIVO
    echo.
    echo   URL PUBLICA:
    type "%CF_URL_FILE%"
    echo.
    echo.
    echo   Comparte este enlace para acceso desde cualquier
    echo   lugar. No necesitas cuenta de Cloudflare.
    echo.
    echo  ═══════════════════════════════════════════════════
    echo.
    echo  Esperando... (el tunel se reconecta solo si falla)
    echo  Cierra esta ventana para detener el tunel.
    echo.

    :: Esperar a que cloudflared termine (crash o cierre)
    :ESPERAR_CF
    tasklist /FI "IMAGENAME eq cloudflared.exe" 2>nul | findstr /i "cloudflared" >nul
    if %errorlevel% equ 0 (
        timeout /t 5 /nobreak >nul
        goto ESPERAR_CF
    )

    echo.
    echo [%date% %time%] Cloudflare Tunnel se desconecto.
    goto RECONECTAR
)

if %INTENTOS% lss 20 (
    echo     ... esperando URL de Cloudflare (intento %INTENTOS%)...
    goto BUSCAR_URL
)

echo     No se pudo obtener la URL. Reintentando...
taskkill /IM cloudflared.exe /F >nul 2>&1

:RECONECTAR
echo.
echo  Verificando conexion a internet...

:CHECK_NET
ping -n 1 1.1.1.1 >nul 2>&1
if %errorlevel% neq 0 (
    echo     Sin internet... reintentando en 5 segundos...
    timeout /t 5 /nobreak >nul
    goto CHECK_NET
)

echo  Internet disponible. Reconectando en 3 segundos...
timeout /t 3 /nobreak >nul

:: Matar cloudflared si sigue corriendo
taskkill /IM cloudflared.exe /F >nul 2>&1
timeout /t 1 /nobreak >nul

goto LOOP
