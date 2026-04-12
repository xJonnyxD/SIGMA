@echo off
:: ============================================================
:: SIGMA — Backup automático de la base de datos
:: ============================================================
:: Programar en Windows Task Scheduler:
::   Acción:    D:\sigma_alcaldia\scripts\backup_automatico.bat
::   Inicio en: D:\sigma_alcaldia
::   Frecuencia: Diariamente a las 2:00 AM
:: ============================================================

cd /d D:\sigma_alcaldia
call venv\Scripts\activate.bat
python manage.py backup_bd --conservar 10

echo Backup completado: %DATE% %TIME%
