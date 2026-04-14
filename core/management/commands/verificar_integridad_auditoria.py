"""
SIGMA v2 — Verificación de integridad del hash chain de auditoría.

Uso:
    python manage.py verificar_integridad_auditoria
    python manage.py verificar_integridad_auditoria --silencioso
"""

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Verifica la integridad criptográfica del log de auditoría'

    def add_arguments(self, parser):
        parser.add_argument(
            '--silencioso', action='store_true',
            help='Solo imprime si hay errores (útil para cron)',
        )

    def handle(self, *args, **options):
        from core.utils_auditoria import verificar_integridad_cadena

        silencioso = options.get('silencioso', False)
        resultado = verificar_integridad_cadena()

        if not silencioso:
            self.stdout.write(f"Total de registros: {resultado['total']}")
            self.stdout.write(f"Válidos:            {resultado['validos']}")
            self.stdout.write(f"Alterados:          {len(resultado['invalidos'])}")

        if resultado['integra']:
            if not silencioso:
                self.stdout.write(self.style.SUCCESS('✅ Cadena de auditoría íntegra.'))
        else:
            self.stdout.write(
                self.style.ERROR(
                    f"❌ ALERTA: {len(resultado['invalidos'])} registros alterados. "
                    f"IDs: {resultado['invalidos']}"
                )
            )

        if resultado.get('error'):
            self.stderr.write(f"Error durante verificación: {resultado['error']}")
