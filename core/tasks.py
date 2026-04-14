"""
SIGMA v2 — Tareas Celery.

Registro de tareas asíncronas y programadas:
  - calcular_predicciones_task   → cada noche a las 02:00
  - sincronizar_federadas_task   → cada 30 minutos
  - enviar_notificacion_ws       → en tiempo real al subir entrega
  - verificar_integridad_task    → cada semana
"""

from celery import shared_task
import logging

logger = logging.getLogger('core')


@shared_task(name='sigma.calcular_predicciones')
def calcular_predicciones_task():
    """Recalcula el semáforo de riesgo para todas las unidades."""
    from django.core.management import call_command
    call_command('calcular_predicciones')
    return 'Predicciones calculadas'


@shared_task(name='sigma.sincronizar_federadas')
def sincronizar_federadas_task():
    """Sincroniza datos con todas las entidades federadas activas."""
    from django.core.management import call_command
    call_command('sincronizar_federadas')
    return 'Sincronización completada'


@shared_task(name='sigma.verificar_integridad')
def verificar_integridad_task():
    """Verifica la integridad del hash chain de auditoría."""
    from core.utils_auditoria import verificar_integridad_cadena
    resultado = verificar_integridad_cadena()
    if not resultado['integra']:
        logger.error(
            'ALERTA DE INTEGRIDAD: %d registros de auditoría alterados. IDs: %s',
            len(resultado['invalidos']), resultado['invalidos']
        )
    return resultado


@shared_task(name='sigma.notificar_entrega_nueva')
def notificar_entrega_nueva(entrega_id: int):
    """
    Envía notificación WebSocket a los admins cuando se sube una nueva entrega.
    Se dispara desde signals.py al hacer post_save en Entrega.
    """
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        from core.models import Entrega

        entrega = Entrega.objects.select_related('unidad', 'creado_por').get(pk=entrega_id)
        channel_layer = get_channel_layer()

        async_to_sync(channel_layer.group_send)(
            'sigma_admins',
            {
                'type': 'notificacion_nueva',
                'evento': 'entrega.nueva',
                'titulo': 'Nueva entrega recibida',
                'mensaje': f'{entrega.unidad.nombre} — {entrega.nombre_informe}',
                'url': f'/historial-entrega/{entrega_id}/',
                'timestamp': entrega.fecha_creacion.isoformat(),
            }
        )
    except Exception as e:
        logger.warning('Error al enviar notificación WS: %s', e)


@shared_task(name='sigma.generar_firma_entrega')
def generar_firma_entrega(entrega_id: int):
    """
    Genera el hash SHA-256 y el token QR para una entrega recién subida.
    Se dispara desde signals.py para no bloquear el request.
    """
    try:
        from core.models import Entrega
        from core.utils_archivos import calcular_hash_archivo, generar_token_verificacion

        entrega = Entrega.objects.get(pk=entrega_id)
        if not entrega.archivo_adjunto:
            return

        with entrega.archivo_adjunto.open('rb') as f:
            archivo_hash = calcular_hash_archivo(f)

        token = generar_token_verificacion(entrega_id, archivo_hash)
        Entrega.objects.filter(pk=entrega_id).update(
            archivo_hash=archivo_hash,
            verificacion_token=token,
        )
        logger.info('Firma QR generada para entrega %d', entrega_id)
    except Exception as e:
        logger.warning('Error al generar firma de entrega %d: %s', entrega_id, e)
