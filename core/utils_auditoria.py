"""
SIGMA — Utilidad de registro de auditoría.

Uso:
    from .utils_auditoria import log_auditoria
    log_auditoria(request, 'crear', 'entregas', 'Entrega "Informe X" creada')
"""

import logging

logger = logging.getLogger(__name__)


def get_ip(request):
    """Obtiene la IP real del cliente (considera proxies)."""
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_auditoria(request, accion, modulo, descripcion=''):
    """
    Registra una acción en el log de auditoría.
    Silencia cualquier error para no interrumpir el flujo principal.
    """
    try:
        from .models import RegistroAuditoria
        usuario = request.user if request.user.is_authenticated else None
        RegistroAuditoria.objects.create(
            usuario=usuario,
            accion=accion,
            modulo=modulo,
            descripcion=descripcion[:500],
            ip=get_ip(request),
        )
    except Exception as e:
        logger.warning('Error al registrar auditoría: %s', e)
