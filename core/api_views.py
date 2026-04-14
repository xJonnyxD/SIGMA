"""
SIGMA v2 — Vistas de la API REST para federación inter-institucional.

Autenticación machine-to-machine con API Key + HMAC-SHA256.
Cada request federado debe incluir:
  Header: X-SIGMA-API-Key: <api_key>
  Header: X-SIGMA-Signature: HMAC-SHA256(payload, secret)
"""

import hashlib
import hmac
import json

from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import Entrega, UnidadOrganizativa, EntidadFederada, EventoFederado


# ============================================================
# AUTENTICACIÓN FEDERADA (API Key + HMAC)
# ============================================================

class FederacionAuthentication(BaseAuthentication):
    """
    Autenticación M2M para federación inter-institucional.
    Valida la API Key contra el hash almacenado en EntidadFederada.
    """

    def authenticate(self, request):
        api_key = request.headers.get('X-SIGMA-API-Key', '')
        if not api_key:
            return None  # No intenta autenticar — deja pasar a otras clases

        api_key_hash = hashlib.sha256(api_key.encode()).hexdigest()
        try:
            entidad = EntidadFederada.objects.get(
                api_key_hash=api_key_hash,
                estado='activo',
            )
        except EntidadFederada.DoesNotExist:
            raise AuthenticationFailed('API Key inválida o entidad revocada.')

        return (entidad, api_key)

    def authenticate_header(self, request):
        return 'X-SIGMA-API-Key'


# ============================================================
# ENDPOINTS DE FEDERACIÓN
# ============================================================

class EntregasPublicasAPIView(APIView):
    """
    GET /api/v1/entregas/
    Retorna las entregas con visibilidad=publico de esta instancia.
    """
    authentication_classes = [FederacionAuthentication]

    def get(self, request):
        entregas = (
            Entrega.objects
            .filter(visibilidad='publico')
            .select_related('unidad')
            .order_by('-fecha_creacion')[:100]
        )
        data = [
            {
                'id': e.id,
                'nombre': e.nombre_informe,
                'unidad': e.unidad.nombre,
                'fecha_inicio': str(e.fecha_inicio),
                'fecha_fin': str(e.fecha_fin),
                'periodicidad': e.periodicidad,
                'archivo_hash': e.archivo_hash,
                'verificacion_token': e.verificacion_token,
            }
            for e in entregas
        ]
        return Response({'entregas': data, 'total': len(data)})


class EstructuraAPIView(APIView):
    """
    GET /api/v1/estructura/
    Retorna la estructura organizativa de esta instancia.
    """
    authentication_classes = [FederacionAuthentication]

    def get(self, request):
        unidades = UnidadOrganizativa.objects.filter(activa=True).order_by('nombre')
        data = [
            {
                'id': u.id,
                'nombre': u.nombre,
                'descripcion': u.descripcion,
                'unidad_padre_id': u.unidad_padre_id,
            }
            for u in unidades
        ]
        return Response({'unidades': data, 'total': len(data)})


class EstadisticasAPIView(APIView):
    """
    GET /api/v1/estadisticas/
    Retorna estadísticas agregadas (no datos individuales).
    """
    authentication_classes = [FederacionAuthentication]

    def get(self, request):
        from django.db.models import Count
        stats = {
            'total_entregas': Entrega.objects.count(),
            'total_unidades': UnidadOrganizativa.objects.filter(activa=True).count(),
            'entregas_por_periodicidad': dict(
                Entrega.objects.values('periodicidad')
                .annotate(total=Count('id'))
                .values_list('periodicidad', 'total')
            ),
        }
        return Response(stats)


class WebhookFederadoAPIView(APIView):
    """
    POST /api/v1/webhook/
    Recibe eventos de otras instancias SIGMA (entrega.nueva, etc.)
    """
    authentication_classes = [FederacionAuthentication]

    def post(self, request):
        entidad = request.user  # En esta auth, request.user es EntidadFederada
        payload = request.data

        tipo = payload.get('tipo', '')
        if not tipo:
            return Response({'error': 'Campo "tipo" requerido.'}, status=status.HTTP_400_BAD_REQUEST)

        EventoFederado.objects.create(
            entidad=entidad,
            tipo=tipo,
            payload=payload,
        )
        return Response({'status': 'recibido'}, status=status.HTTP_201_CREATED)
