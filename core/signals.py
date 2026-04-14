"""
SIGMA v2 — Señales de la aplicación core.
"""

import logging

from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

logger = logging.getLogger('core')


@receiver(post_save, sender=User)
def crear_perfil_usuario(sender, instance, created, **kwargs):
    """Crea automáticamente un PerfilUsuario cuando se crea un User."""
    if created:
        from .models import PerfilUsuario
        PerfilUsuario.objects.get_or_create(usuario=instance)


@receiver(post_save, sender='core.Entrega')
def entrega_post_save(sender, instance, created, **kwargs):
    """
    Al guardar una Entrega con archivo adjunto:
      - Genera hash SHA-256 + token QR de verificación (tarea Celery)
      - Notifica a admins vía WebSocket (tarea Celery)
    """
    if not instance.archivo_adjunto:
        return

    # Solo cuando hay archivo nuevo o aún no tiene hash
    if not instance.archivo_hash:
        try:
            from .tasks import generar_firma_entrega
            generar_firma_entrega.delay(instance.pk)
        except Exception as e:
            logger.warning('No se pudo encolar generar_firma_entrega: %s', e)

    # Notificar a admins (solo en creaciones, no en ediciones)
    if created:
        try:
            from .tasks import notificar_entrega_nueva
            notificar_entrega_nueva.delay(instance.pk)
        except Exception as e:
            logger.warning('No se pudo encolar notificar_entrega_nueva: %s', e)
