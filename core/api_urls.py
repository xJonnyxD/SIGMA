"""
SIGMA v2 — Rutas de la API REST.
Usadas para federación M2M y consumo externo autenticado.
"""

from django.urls import path
from . import api_views

urlpatterns = [
    # Federación — endpoints consumidos por otras instancias SIGMA
    path('v1/entregas/', api_views.EntregasPublicasAPIView.as_view(), name='api_entregas'),
    path('v1/estructura/', api_views.EstructuraAPIView.as_view(), name='api_estructura'),
    path('v1/estadisticas/', api_views.EstadisticasAPIView.as_view(), name='api_estadisticas'),
    path('v1/webhook/', api_views.WebhookFederadoAPIView.as_view(), name='api_webhook'),
]
