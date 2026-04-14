"""
WebSocket URL routing para SIGMA v2.
"""

from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'^ws/notificaciones/$', consumers.NotificacionesConsumer.as_asgi()),
]
