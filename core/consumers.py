"""
WebSocket consumers para SIGMA v2.

Eventos soportados:
  - entrega.nueva         → notifica a admins cuando se sube un documento
  - solicitud.respondida  → notifica al colaborador que su solicitud fue respondida
  - comunicado.publicado  → notifica a todos los usuarios autenticados
"""

import json
from channels.generic.websocket import AsyncWebsocketConsumer


class NotificacionesConsumer(AsyncWebsocketConsumer):
    """Consumer principal — un canal por usuario + canal global de admins."""

    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close()
            return

        self.user_id = user.id
        self.user_group = f'user_{user.id}'
        self.global_group = 'sigma_global'

        # Unirse al canal personal del usuario
        await self.channel_layer.group_add(self.user_group, self.channel_name)

        # Si es admin, unirse al canal de administradores
        if user.is_staff:
            await self.channel_layer.group_add('sigma_admins', self.channel_name)

        # Canal global (comunicados a todos)
        await self.channel_layer.group_add(self.global_group, self.channel_name)

        await self.accept()

    async def disconnect(self, close_code):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            return

        await self.channel_layer.group_discard(self.user_group, self.channel_name)
        await self.channel_layer.group_discard(self.global_group, self.channel_name)

        if user.is_staff:
            await self.channel_layer.group_discard('sigma_admins', self.channel_name)

    async def receive(self, text_data):
        """El cliente puede enviar 'ping' para mantener viva la conexión."""
        try:
            data = json.loads(text_data)
            if data.get('type') == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
        except (json.JSONDecodeError, KeyError):
            pass

    # ---- Handlers de eventos enviados desde el servidor ----

    async def notificacion_nueva(self, event):
        """Envía una notificación al cliente WebSocket."""
        await self.send(text_data=json.dumps({
            'type': event.get('evento', 'notificacion'),
            'titulo': event.get('titulo', ''),
            'mensaje': event.get('mensaje', ''),
            'url': event.get('url', ''),
            'timestamp': event.get('timestamp', ''),
        }))

    async def contador_actualizado(self, event):
        """Actualiza el badge de notificaciones en la navbar."""
        await self.send(text_data=json.dumps({
            'type': 'contador',
            'total': event.get('total', 0),
        }))
