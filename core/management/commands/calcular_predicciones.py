"""
SIGMA v2 — Motor de predicción de cumplimiento documental.

Calcula el semáforo de riesgo por unidad organizativa basado en
el historial de entregas a tiempo. Sin ML externo — scoring Python puro.

Uso:
    python manage.py calcular_predicciones
    python manage.py calcular_predicciones --unidad 5

Celery Beat lo ejecuta automáticamente cada noche a las 02:00.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db.models import Count, Q


class Command(BaseCommand):
    help = 'Calcula predicciones de cumplimiento para todas las unidades'

    def add_arguments(self, parser):
        parser.add_argument(
            '--unidad', type=int, default=None,
            help='ID de unidad específica (omitir para calcular todas)',
        )

    def handle(self, *args, **options):
        from core.models import UnidadOrganizativa, Entrega, PrediccionCumplimiento

        unidad_id = options.get('unidad')
        if unidad_id:
            unidades = UnidadOrganizativa.objects.filter(pk=unidad_id, activa=True)
        else:
            unidades = UnidadOrganizativa.objects.filter(activa=True)

        total = unidades.count()
        self.stdout.write(f'Calculando predicciones para {total} unidades...')

        actualizadas = 0
        for unidad in unidades:
            prediccion = self._calcular(unidad)
            PrediccionCumplimiento.objects.update_or_create(
                unidad=unidad,
                defaults={
                    'porcentaje':      prediccion['porcentaje'],
                    'nivel':           prediccion['nivel'],
                    'entregas_total':  prediccion['total'],
                    'entregas_tiempo': prediccion['a_tiempo'],
                },
            )
            actualizadas += 1

        self.stdout.write(
            self.style.SUCCESS(f'✅ {actualizadas} predicciones actualizadas.')
        )

    def _calcular(self, unidad) -> dict:
        """
        Scoring basado en el ratio de entregas que se subieron
        antes o en la fecha de vencimiento (fecha_fin).

        Semáforo:
          verde    ≥ 85 %
          amarillo 60–84 %
          rojo     < 60 %
        """
        from core.models import Entrega

        # Últimas 12 entregas con archivo adjunto (muestra representativa)
        entregas = (
            Entrega.objects
            .filter(unidad=unidad)
            .exclude(archivo_adjunto='')
            .exclude(archivo_adjunto__isnull=True)
            .order_by('-fecha_creacion')[:24]
        )

        total = entregas.count()
        if total == 0:
            return {'porcentaje': 0.0, 'nivel': 'amarillo', 'total': 0, 'a_tiempo': 0}

        # "A tiempo" = subida antes o en la fecha_fin del período
        a_tiempo = sum(
            1 for e in entregas
            if e.fecha_creacion.date() <= e.fecha_fin
        )

        porcentaje = round((a_tiempo / total) * 100, 1)

        if porcentaje >= 85:
            nivel = 'verde'
        elif porcentaje >= 60:
            nivel = 'amarillo'
        else:
            nivel = 'rojo'

        return {
            'porcentaje': porcentaje,
            'nivel': nivel,
            'total': total,
            'a_tiempo': a_tiempo,
        }
