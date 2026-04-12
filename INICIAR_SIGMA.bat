@echo off
chcp 65001 >nul 2>&1
title SIGMA — Inicio completo
color 0A

:: ============================================================
:: SIGMA — Script de inicio todo-en-uno
:: ============================================================
:: Inicia: OnlyOffice (Docker), Django, Cloudflare Tunnel
:: Auto-reinicia si algo falla o se pierde la conexión
:: Doble clic para ejecutar
:: ============================================================

set "PROYECTO=D:\sigma_alcaldia"
set "VENV=%PROYECTO%\venv\Scripts"
set "DJANGO_PORT=8000"
set "ONLYOFFICE_PORT=8080"

echo.
echo  ╔══════════════════════════════════════════════════════╗
echo  ║          SIGMA — Inicio Completo del Sistema        ║
echo  ║                                                     ║
echo  ║  [1] OnlyOffice (Docker)  — Word, Excel, PPT       ║
echo  ║  [2] Django               — Servidor web            ║
echo  ║  [3] Cloudflare Tunnel    — Acceso remoto           ║
echo  ╚══════════════════════════════════════════════════════╝
echo.

:: ─── Paso 1: OnlyOffice (Docker) ────────────────────────────
echo [1/3] Iniciando OnlyOffice Document Server (Docker)...

:: Verificar que Docker Desktop esté corriendo
docker info >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo  ⚠  Docker Desktop no esta corriendo.
    echo     Intentando iniciar Docker Desktop...
    start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    echo     Esperando que Docker inicie (puede tardar 30-60 seg)...
    :ESPERAR_DOCKER
    timeout /t 5 /nobreak >nul
    docker info >nul 2>&1
    if %errorlevel% neq 0 (
        echo     ... todavia iniciando Docker...
        goto ESPERAR_DOCKER
    )
    echo     ✓ Docker Desktop listo.
)

:: Iniciar contenedor OnlyOffice
cd /d "%PROYECTO%"
docker compose -f docker-compose.onlyoffice.yml up -d 2>nul
if %errorlevel% neq 0 (
    docker-compose -f docker-compose.onlyoffice.yml up -d 2>nul
)

:: Esperar a que OnlyOffice responda
echo     Esperando que OnlyOffice este listo...
:ESPERAR_OO
timeout /t 3 /nobreak >nul
curl -s -o nul -w "%%{http_code}" http://localhost:%ONLYOFFICE_PORT%/ | findstr /r "200 302" >nul 2>&1
if %errorlevel% neq 0 (
    echo     ... OnlyOffice iniciando (esto puede tardar 1-2 min)...
    goto ESPERAR_OO
)
echo  ✓  OnlyOffice listo en http://localhost:%ONLYOFFICE_PORT%
echo.

:: ─── Paso 2: Django ─────────────────────────────────────────
echo [2/3] Iniciando servidor Django...

:: Matar instancias previas de Django en el puerto 8000
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%DJANGO_PORT% " ^| findstr "LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
)

:: Iniciar Django en segundo plano con auto-restart
start "SIGMA-Django" /min cmd /c "%PROYECTO%\SIGMA_DJANGO.bat"
timeout /t 3 /nobreak >nul
echo  ✓  Django iniciado en http://localhost:%DJANGO_PORT%
echo.

:: ─── Paso 3: Cloudflare Tunnel ──────────────────────────────
echo [3/3] Iniciando Cloudflare Tunnel con auto-reconexion...

:: Matar instancias previas de cloudflared
taskkill /IM cloudflared.exe /F >nul 2>&1
timeout /t 1 /nobreak >nul

:: Iniciar Cloudflare Tunnel en segundo plano con auto-restart
start "SIGMA-Cloudflare" /min cmd /c "%PROYECTO%\SIGMA_CLOUDFLARE.bat"

:: Esperar a que cloudflared genere la URL
echo     Esperando URL publica de Cloudflare...
set "CF_URL_FILE=%PROYECTO%\cloudflare_url.txt"
if exist "%CF_URL_FILE%" del "%CF_URL_FILE%"

set "INTENTOS=0"
:ESPERAR_URL
timeout /t 2 /nobreak >nul
set /a INTENTOS+=1
if exist "%CF_URL_FILE%" goto URL_LISTA
if %INTENTOS% gtr 15 (
    echo     URL no detectada aun. Revisa la ventana SIGMA-Cloudflare.
    goto MOSTRAR_FINAL
)
echo     ... conectando a Cloudflare...
goto ESPERAR_URL

:URL_LISTA
set /p CF_URL=<"%CF_URL_FILE%"
echo.
echo  ╔══════════════════════════════════════════════════════╗
echo  ║       ✓  CLOUDFLARE TUNNEL CONECTADO                ║
echo  ║                                                     ║
echo  ║  URL PUBLICA:                                       ║
echo  ║  %CF_URL%
echo  ║                                                     ║
echo  ║  Comparte este link para acceso remoto              ║
echo  ╚══════════════════════════════════════════════════════╝

:MOSTRAR_FINAL
echo.
echo  ╔══════════════════════════════════════════════════════╗
echo  ║              ✓ SIGMA COMPLETAMENTE LISTO            ║
echo  ╠══════════════════════════════════════════════════════╣
echo  ║                                                     ║
echo  ║  Local:       http://localhost:8000                  ║
echo  ║  OnlyOffice:  http://localhost:8080                  ║
echo  ║                                                     ║
echo  ╠══════════════════════════════════════════════════════╣
echo  ║  Presiona cualquier tecla para DETENER TODO          ║
echo  ╚══════════════════════════════════════════════════════╝
echo.

pause >nul

:: ─── Apagar todo ─────────────────────────────────────────────
echo.
echo  Deteniendo servicios...
taskkill /FI "WINDOWTITLE eq SIGMA-Django*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq SIGMA-Cloudflare*" /F >nul 2>&1
taskkill /IM cloudflared.exe /F >nul 2>&1

:: Buscar y matar procesos Python que corren manage.py runserver
for /f "tokens=2" %%a in ('wmic process where "commandline like '%%manage.py runserver%%'" get processid /value 2^>nul ^| findstr "="') do (
    taskkill /PID %%a /F >nul 2>&1
)

:: Limpiar archivo de URL temporal
if exist "%CF_URL_FILE%" del "%CF_URL_FILE%"

echo  ✓  Django detenido
echo  ✓  Cloudflare Tunnel detenido
echo  (OnlyOffice Docker sigue corriendo en segundo plano)
echo.
echo  Para detener OnlyOffice tambien:
echo    docker compose -f docker-compose.onlyoffice.yml down
echo.
timeout /t 3 >nul
