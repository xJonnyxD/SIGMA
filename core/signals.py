"""
SIGMA — Señales de la aplicación core.
"""

from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import PerfilUsuario


@receiver(post_save, sender=User)
def crear_perfil_usuario(sender, instance, created, **kwargs):
    """Crea automáticamente un PerfilUsuario cuando se crea un User."""
    if created:
        PerfilUsuario.objects.get_or_create(usuario=instance)
