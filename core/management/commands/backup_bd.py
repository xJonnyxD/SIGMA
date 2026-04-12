"""
SIGMA — Comando de backup de la base de datos.

Uso:
    python manage.py backup_bd               # backup normal
    python manage.py backup_bd --conservar 5 # mantiene últimos 5 backups

Genera un archivo .sql en backups/ con timestamp.
Puede programarse con el Task Scheduler de Windows.
"""

import os
import subprocess
import glob
from datetime import datetime

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Crea un backup de la base de datos PostgreSQL'

    def add_arguments(self, parser):
        parser.add_argument(
            '--conservar',
            type=int,
            default=10,
            help='Número de backups a conservar (por defecto: 10)',
        )

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        backup_dir = os.path.join(settings.BASE_DIR, 'backups')
        os.makedirs(backup_dir, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = os.path.join(backup_dir, f'sigma_backup_{timestamp}.sql')

        env = os.environ.copy()
        env['PGPASSWORD'] = db.get('PASSWORD', '')

        self.stdout.write(f'Creando backup: {filename}')

        try:
            result = subprocess.run([
                'pg_dump',
                '-h', db.get('HOST', 'localhost'),
                '-p', str(db.get('PORT', '5432')),
                '-U', db.get('USER', 'postgres'),
                '-d', db.get('NAME', ''),
                '-f', filename,
                '--no-password',
            ], env=env, capture_output=True, text=True, timeout=300)

            if result.returncode != 0:
                self.stderr.write(self.style.ERROR(f'Error en pg_dump: {result.stderr}'))
                return

            size_mb = os.path.getsize(filename) / (1024 * 1024)
            self.stdout.write(
                self.style.SUCCESS(f'Backup creado: {filename} ({size_mb:.1f} MB)')
            )

            # Limpiar backups antiguos
            conservar = options['conservar']
            backups = sorted(glob.glob(os.path.join(backup_dir, 'sigma_backup_*.sql')))
            eliminar = backups[:-conservar] if len(backups) > conservar else []
            for viejo in eliminar:
                os.remove(viejo)
                self.stdout.write(f'Eliminado: {os.path.basename(viejo)}')

            self.stdout.write(
                self.style.SUCCESS(
                    f'Total backups conservados: {min(len(backups), conservar)}'
                )
            )

        except FileNotFoundError:
            self.stderr.write(
                self.style.ERROR(
                    'pg_dump no encontrado. Asegúrate de que PostgreSQL esté en el PATH.'
                )
            )
        except subprocess.TimeoutExpired:
            self.stderr.write(self.style.ERROR('El backup excedió el tiempo límite (5 min).'))
