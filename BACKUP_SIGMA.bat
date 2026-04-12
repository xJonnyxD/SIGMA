@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1
title SIGMA - Backup Completo

echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║              SIGMA - BACKUP COMPLETO                    ║
echo ║        Base de datos + Proyecto completo                ║
echo ╚══════════════════════════════════════════════════════════╝
echo.

:: ─── Configuración ───────────────────────────────────────────
set PROYECTO=D:\sigma_alcaldia
set DB_NAME=sigma_db
set DB_USER=postgres
set DB_PASS=
set DB_HOST=localhost
set DB_PORT=5432

:: Leer DB_PASSWORD desde .env si existe
if exist "%PROYECTO%\.env" (
    for /f "tokens=1,* delims==" %%a in ('findstr /b "DB_PASSWORD" "%PROYECTO%\.env"') do set DB_PASS=%%b
)

:: Carpeta destino con timestamp
for /f "tokens=1-3 delims=/" %%a in ("%date%") do (
    set DIA=%%a
    set MES=%%b
    set ANO=%%c
)
for /f "tokens=1-2 delims=: " %%a in ("%time%") do (
    set HORA=%%a
    set MIN=%%b
)
:: Quitar espacios del día/hora
set HORA=%HORA: =0%
set MIN=%MIN: =0%

set NOMBRE_BACKUP=SIGMA_BACKUP_%ANO%%MES%%DIA%_%HORA%%MIN%
set DESTINO=%PROYECTO%\%NOMBRE_BACKUP%

echo [1/5] Creando carpeta de backup...
mkdir "%DESTINO%" 2>nul
if errorlevel 1 (
    echo   ERROR: No se pudo crear la carpeta de backup.
    pause & exit /b 1
)
echo   OK: %DESTINO%
echo.

:: ─── Dump de la base de datos ────────────────────────────────
echo [2/5] Haciendo backup de la base de datos...
echo   DB: %DB_NAME% @ %DB_HOST%:%DB_PORT%

:: Intentar encontrar pg_dump automáticamente
set PG_DUMP=
if exist "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe" set PG_DUMP=C:\Program Files\PostgreSQL\17\bin\pg_dump.exe
if exist "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" set PG_DUMP=C:\Program Files\PostgreSQL\16\bin\pg_dump.exe
if exist "C:\Program Files\PostgreSQL\15\bin\pg_dump.exe" set PG_DUMP=C:\Program Files\PostgreSQL\15\bin\pg_dump.exe
if exist "C:\Program Files\PostgreSQL\14\bin\pg_dump.exe" set PG_DUMP=C:\Program Files\PostgreSQL\14\bin\pg_dump.exe

if "%PG_DUMP%"=="" (
    where pg_dump >nul 2>&1
    if not errorlevel 1 set PG_DUMP=pg_dump
)

if "%PG_DUMP%"=="" (
    echo   ADVERTENCIA: No se encontro pg_dump. Saltando backup de BD.
    echo   Instala PostgreSQL o agrega su bin al PATH.
    echo   Se copiaran solo los archivos del proyecto.
    echo.
    goto COPIA_ARCHIVOS
)

set PGPASSWORD=%DB_PASS%
"%PG_DUMP%" -h %DB_HOST% -p %DB_PORT% -U %DB_USER% -d %DB_NAME% -f "%DESTINO%\sigma_db.sql" --no-password 2>"%DESTINO%\pg_dump_error.txt"

if errorlevel 1 (
    echo   ERROR al hacer pg_dump. Ver: %DESTINO%\pg_dump_error.txt
    echo   Continuando con la copia del proyecto...
) else (
    del "%DESTINO%\pg_dump_error.txt" 2>nul
    echo   OK: sigma_db.sql generado correctamente
)
echo.

:COPIA_ARCHIVOS
:: ─── Copia del proyecto ──────────────────────────────────────
echo [3/5] Copiando archivos del proyecto...
echo   (Excluye: venv, __pycache__, .pyc, logs temporales)
echo.

xcopy "%PROYECTO%" "%DESTINO%\sigma_alcaldia\" ^
    /E /H /Y /Q ^
    /EXCLUDE:"%TEMP%\sigma_exclude.txt" ^
    2>nul

:: Crear archivo de exclusiones
(
    echo venv\
    echo __pycache__\
    echo .pyc
    echo .pyo
    echo cloudflare_log.txt
    echo cloudflare_url.txt
    echo %NOMBRE_BACKUP%\
    echo SIGMA_BACKUP_
) > "%TEMP%\sigma_exclude.txt"

:: Hacer la copia real con exclusiones
if exist "%DESTINO%\sigma_alcaldia\" rmdir /s /q "%DESTINO%\sigma_alcaldia\" 2>nul
xcopy "%PROYECTO%" "%DESTINO%\sigma_alcaldia\" ^
    /E /H /Y /Q ^
    /EXCLUDE:"%TEMP%\sigma_exclude.txt"

echo   OK: Proyecto copiado
echo.

:: ─── Generar RESTAURAR.md ────────────────────────────────────
echo [4/5] Generando guia de restauracion...

(
echo # SIGMA - Guia de Restauracion
echo.
echo Backup generado: %date% %time%
echo.
echo ---
echo.
echo ## Requisitos previos
echo.
echo Instalar el siguiente software antes de restaurar:
echo.
echo 1. **Python 3.13** - https://www.python.org/downloads/
echo    - Marcar "Add Python to PATH" durante instalacion
echo.
echo 2. **PostgreSQL 15 o superior** - https://www.postgresql.org/download/windows/
echo    - Usuario y contrasena: ver archivo .env
echo.
echo 3. **Docker Desktop** - https://www.docker.com/products/docker-desktop/
echo    - Para OnlyOffice Document Server
echo.
echo 4. **cloudflared** (para acceso remoto):
echo    winget install Cloudflare.cloudflared
echo.
echo ---
echo.
echo ## Pasos de restauracion
echo.
echo ### 1. Copiar el proyecto
echo ```
echo # Copiar la carpeta sigma_alcaldia a D:\sigma_alcaldia
echo # (o donde prefieras, actualizar rutas en .env si es necesario)
echo ```
echo.
echo ### 2. Crear el entorno virtual
echo ```
echo cd D:\sigma_alcaldia
echo python -m venv venv
echo venv\Scripts\activate
echo pip install -r requirements.txt
echo ```
echo.
echo ### 3. Configurar variables de entorno
echo ```
echo # El archivo .env ya esta incluido en el backup
echo # Verificar que las credenciales sean correctas
echo # Editar D:\sigma_alcaldia\.env si es necesario
echo ```
echo.
echo ### 4. Restaurar la base de datos
echo ```
echo # Abrir psql como superusuario:
echo psql -U postgres
echo.
echo # Dentro de psql, crear la BD:
echo CREATE DATABASE sigma_db;
echo \q
echo.
echo # Restaurar el dump:
echo psql -U postgres -d sigma_db -f sigma_db.sql
echo ```
echo.
echo ### 5. Aplicar migraciones
echo ```
echo cd D:\sigma_alcaldia
echo venv\Scripts\activate
echo python manage.py migrate
echo ```
echo.
echo ### 6. Levantar OnlyOffice (Docker)
echo ```
echo # Asegurarse que Docker Desktop este corriendo
echo docker pull onlyoffice/documentserver
echo # (el docker-compose.onlyoffice.yml esta en el proyecto)
echo ```
echo.
echo ### 7. Iniciar el sistema
echo ```
echo # Doble clic en:
echo INICIAR_SIGMA.bat
echo ```
echo.
echo ---
echo.
echo ## Credenciales por defecto
echo.
echo - **BD:** ver credenciales en .env
echo - **OnlyOffice JWT:** sigma_onlyoffice_2026
echo - **Usuario admin:** ver en la BD restaurada
echo.
echo ---
echo.
echo ## Estructura del backup
echo.
echo ```
echo %NOMBRE_BACKUP%\
echo   sigma_db.sql          <- Dump completo de PostgreSQL
echo   sigma_alcaldia\       <- Todo el codigo fuente
echo     .env                <- Variables de entorno (SECRETO)
echo     requirements.txt    <- Dependencias Python
echo     manage.py
echo     config\
echo     core\
echo     media\              <- Archivos subidos por usuarios
echo     INICIAR_SIGMA.bat
echo     SIGMA_DJANGO.bat
echo     SIGMA_CLOUDFLARE.bat
echo ```
) > "%DESTINO%\RESTAURAR.md"

echo   OK: RESTAURAR.md generado
echo.

:: ─── Resumen ─────────────────────────────────────────────────
echo [5/5] Calculando tamano del backup...

set SIZE=0
for /r "%DESTINO%" %%f in (*) do set /a SIZE+=1

echo.
echo ════════════════════════════════════════════════════════════
echo   BACKUP COMPLETADO
echo ════════════════════════════════════════════════════════════
echo.
echo   Ubicacion: %DESTINO%
echo   Archivos:  %SIZE% archivos
echo.
echo   Contenido del backup:
if exist "%DESTINO%\sigma_db.sql" (
    echo   [OK] sigma_db.sql  - Base de datos PostgreSQL
) else (
    echo   [!!] sigma_db.sql  - NO generado (ver instrucciones en RESTAURAR.md)
)
echo   [OK] sigma_alcaldia\ - Codigo fuente del proyecto
echo   [OK] RESTAURAR.md    - Guia de restauracion
echo.
echo   PROXIMOS PASOS:
echo   1. Copia la carpeta "%NOMBRE_BACKUP%\" a tu USB
echo   2. Verifica que se copio correctamente antes de formatear
echo   3. Al restaurar, sigue las instrucciones de RESTAURAR.md
echo.
echo ════════════════════════════════════════════════════════════
echo.

del "%TEMP%\sigma_exclude.txt" 2>nul

:: Abrir carpeta del backup en el explorador
start "" explorer "%DESTINO%"

echo Presiona cualquier tecla para cerrar...
pause >nul
endlocal
