"""
SIGMA — Context processors globales.
Se inyectan en todos los templates automáticamente.
"""

from django.conf import settings
from django.db.models import Q
from django.utils import timezone


def notificaciones(request):
    """
    Inyecta el conteo de comunicados no leídos para el usuario actual.
    Solo se ejecuta si el usuario está autenticado.
    """
    if not request.user.is_authenticated:
        return {'comunicados_no_leidos': 0}

    try:
        from .models import Comunicado, LecturaComunicado
        from datetime import date

        # Comunicados vigentes dirigidos a este usuario
        ya_leidos = LecturaComunicado.objects.filter(
            usuario=request.user
        ).values_list('comunicado_id', flat=True)

        # Unidad del colaborador (si tiene)
        unidad = None
        if hasattr(request.user, 'colaborador'):
            unidad = getattr(request.user.colaborador, 'unidad', None)

        filtro_unidad = Q(dirigido_a_todas=True)
        if unidad:
            filtro_unidad |= Q(unidades_especificas=unidad)

        no_leidos = (
            Comunicado.objects
            .filter(activo=True)
            .filter(filtro_unidad)
            .filter(
                Q(fecha_expiracion__isnull=True) |
                Q(fecha_expiracion__gte=date.today())
            )
            .exclude(pk__in=ya_leidos)
            .distinct()
            .count()
        )
    except Exception:
        no_leidos = 0

    return {'comunicados_no_leidos': no_leidos}


def identidad_entidad(request):
    """
    Inyecta el nombre de la entidad configurada en .env.
    Permite que los templates usen {{ SIGMA_NOMBRE_ENTIDAD }} sin hardcoding.
    """
    return {
        'SIGMA_NOMBRE_ENTIDAD': getattr(settings, 'SIGMA_NOMBRE_ENTIDAD', 'Entidad Pública'),
        'SIGMA_NOMBRE_CORTO':   getattr(settings, 'SIGMA_NOMBRE_CORTO',   'SIGMA'),
    }
