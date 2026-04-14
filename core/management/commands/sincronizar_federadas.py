"""
SIGMA v2 — Sincronización con entidades federadas.

Consume la API REST de cada entidad activa y almacena
los eventos/datos en la base de datos local.

Uso:
    python manage.py sincronizar_federadas
    python manage.py sincronizar_federadas --entidad 3
"""

import json
import hashlib
import hmac
import urllib.request
import urllib.error

from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone


class Command(BaseCommand):
    help = 'Sincroniza datos con las entidades federadas activas'

    def add_arguments(self, parser):
        parser.add_argument(
            '--entidad', type=int, default=None,
            help='ID de EntidadFederada específica (omitir para todas)',
        )

    def handle(self, *args, **options):
        from core.models import EntidadFederada, AcuerdoFederacion, EventoFederado

        entidad_id = options.get('entidad')
        if entidad_id:
            entidades = EntidadFederada.objects.filter(pk=entidad_id, estado='activo')
        else:
            entidades = EntidadFederada.objects.filter(estado='activo')

        self.stdout.write(f'Sincronizando {entidades.count()} entidades...')

        for entidad in entidades:
            acuerdos = entidad.acuerdos.filter(
                activo=True,
                direccion__in=['recibir', 'bidireccional'],
            )
            for acuerdo in acuerdos:
                self._sincronizar(entidad, acuerdo)

            entidad.ultimo_sync = timezone.now()
            entidad.save(update_fields=['ultimo_sync'])

        self.stdout.write(self.style.SUCCESS('✅ Sincronización completada.'))

    def _sincronizar(self, entidad, acuerdo):
        """Llama al endpoint correspondiente de la entidad remota."""
        endpoint_map = {
            'entregas_publicas': '/api/v1/entregas/',
            'estructura':        '/api/v1/estructura/',
            'estadisticas':      '/api/v1/estadisticas/',
        }
        path = endpoint_map.get(acuerdo.tipo_datos)
        if not path:
            return

        url = entidad.url_base.rstrip('/') + path
        api_key = getattr(settings, 'SIGMA_FEDERACION_KEY', '')
        if not api_key:
            self.stderr.write(f'  ⚠️  SIGMA_FEDERACION_KEY no configurada — saltando {entidad.nombre}')
            return

        try:
            req = urllib.request.Request(url, headers={'X-SIGMA-API-Key': api_key})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())

            from core.models import EventoFederado
            EventoFederado.objects.create(
                entidad=entidad,
                tipo='estructura.actualizada' if acuerdo.tipo_datos == 'estructura' else 'entrega.nueva',
                payload=data,
                procesado=True,
            )
            self.stdout.write(f'  ✅ {entidad.nombre} — {acuerdo.get_tipo_datos_display()}')
        except urllib.error.URLError as e:
            self.stderr.write(f'  ❌ {entidad.nombre}: {e}')
