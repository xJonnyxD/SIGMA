"""
SIGMA — Comando de gestión: enviar_recordatorios

Envía notificaciones automáticas por email, SMS y/o WhatsApp para:
  1. Recordatorios de EventoCalendario (según campo recordatorio_dias)
  2. Vencimientos de SolicitudPuntual próximos (dentro de 3 días)
  3. Vencimientos de Entrega próximos (dentro de 3 días)

Uso:
    python manage.py enviar_recordatorios
    python manage.py enviar_recordatorios --dry-run    # Solo simula, no envía
    python manage.py enviar_recordatorios --dias 5    # Ventana para solicitudes/entregas

Programar con Windows Task Scheduler:
    Acción: venv\\Scripts\\python manage.py enviar_recordatorios
    Inicio: D:\\sigma_alcaldia
    Frecuencia: Diaria (08:00 AM recomendado)

Programar con cron (Linux/Mac):
    0 8 * * * cd /ruta/sigma && venv/bin/python manage.py enviar_recordatorios
"""

import logging
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from core.models import (
    Entrega, EventoCalendario, PerfilUsuario, SolicitudPuntual,
)
from core.notificaciones import notificar_usuario

logger = logging.getLogger('core')


class Command(BaseCommand):
    help = 'Envía recordatorios por email/SMS/WhatsApp de eventos y vencimientos próximos'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            dest='dry_run',
            help='Simula el envío sin enviar mensajes reales. Útil para pruebas.',
        )
        parser.add_argument(
            '--dias',
            type=int,
            default=3,
            dest='dias',
            help='Días de antelación para notificar solicitudes y entregas (default: 3).',
        )

    def handle(self, *args, **options):
        hoy     = date.today()
        dry     = options['dry_run']
        dias    = options['dias']
        total   = 0

        if dry:
            self.stdout.write(self.style.WARNING('=' * 55))
            self.stdout.write(self.style.WARNING('  DRY RUN - No se enviara ningun mensaje real'))
            self.stdout.write(self.style.WARNING('=' * 55))

        self.stdout.write(f'\nFecha: {hoy}  |  Ventana solicitudes/entregas: {dias} días\n')

        # ══════════════════════════════════════════════════════════
        # 1. RECORDATORIOS DE EVENTOS DEL CALENDARIO
        # ══════════════════════════════════════════════════════════
        self.stdout.write(self.style.HTTP_INFO('-- Eventos del calendario --'))

        eventos_qs = EventoCalendario.objects.filter(
            recordatorio_dias__gt=0,
            recordatorio_email_enviado=False,
            fecha_inicio__gte=hoy,
        ).select_related('creado_por', 'creado_por__perfil')

        n_eventos = 0
        for ev in eventos_qs:
            fecha_aviso = ev.fecha_inicio - timedelta(days=ev.recordatorio_dias)
            if fecha_aviso > hoy:
                continue  # Aún no es el momento de avisar

            dias_restantes = (ev.fecha_inicio - hoy).days

            # Obtener perfil del creador
            try:
                perfil = ev.creado_por.perfil
            except Exception:
                perfil, _ = PerfilUsuario.objects.get_or_create(usuario=ev.creado_por)

            asunto = f'Recordatorio SIGMA: "{ev.titulo}" en {dias_restantes} día(s)'
            msg_sms = (
                f'SIGMA — Recordatorio: "{ev.titulo}" '
                f'el {ev.fecha_inicio.strftime("%d/%m/%Y")}. '
                f'Alcaldía San Salvador Centro.'
            )[:160]
            context = {
                'evento':          ev,
                'dias_restantes':  dias_restantes,
                'hoy':             hoy,
            }

            if not dry:
                canales = notificar_usuario(
                    perfil, asunto,
                    'core/email/recordatorio_evento.html',
                    context, msg_sms,
                )
                # Marcar como enviado para no repetir
                ev.recordatorio_email_enviado = True
                ev.save(update_fields=['recordatorio_email_enviado'])
            else:
                canales = ['(dry-run)']

            self.stdout.write(
                f'  [evento] "{ev.titulo}" → {ev.creado_por.username}'
                f' → canales: {canales or ["(sin canales activos)"]}'
            )
            n_eventos += 1
            total     += 1

        self.stdout.write(f'  Total eventos: {n_eventos}\n')

        # ══════════════════════════════════════════════════════════
        # 2. SOLICITUDES PUNTUALES PRÓXIMAS A VENCER
        # ══════════════════════════════════════════════════════════
        self.stdout.write(self.style.HTTP_INFO('-- Solicitudes proximas --'))

        solicitudes = SolicitudPuntual.objects.filter(
            activa=True,
            fecha_limite__gte=hoy,
            fecha_limite__lte=hoy + timedelta(days=dias),
        )

        n_sol = 0
        for sol in solicitudes:
            dias_restantes = (sol.fecha_limite - hoy).days

            # Obtener perfiles de los destinatarios
            if sol.dirigido_a_todas:
                perfiles = PerfilUsuario.objects.filter(
                    usuario__colaborador__activo=True,
                ).select_related('usuario')
            else:
                perfiles = PerfilUsuario.objects.filter(
                    usuario__colaborador__unidad__in=sol.unidades_especificas.all(),
                    usuario__colaborador__activo=True,
                ).select_related('usuario')

            asunto = f'SIGMA: "{sol.titulo}" vence en {dias_restantes} día(s)'
            msg_sms = (
                f'SIGMA — "{sol.titulo}" vence el '
                f'{sol.fecha_limite.strftime("%d/%m/%Y")}. '
                f'Alcaldía San Salvador Centro.'
            )[:160]
            context = {
                'solicitud':      sol,
                'dias_restantes': dias_restantes,
                'hoy':            hoy,
            }

            for perfil in perfiles:
                if not dry:
                    notificar_usuario(
                        perfil, asunto,
                        'core/email/recordatorio_solicitud.html',
                        context, msg_sms,
                    )
                n_sol += 1
                total += 1

            self.stdout.write(
                f'  [solicitud] "{sol.titulo}" (vence {sol.fecha_limite})'
                f' → {perfiles.count()} destinatario(s)'
            )

        self.stdout.write(f'  Total notif. solicitudes: {n_sol}\n')

        # ══════════════════════════════════════════════════════════
        # 3. ENTREGAS PRÓXIMAS A VENCER
        # ══════════════════════════════════════════════════════════
        self.stdout.write(self.style.HTTP_INFO('-- Entregas proximas --'))

        entregas = Entrega.objects.filter(
            fecha_fin__gte=hoy,
            fecha_fin__lte=hoy + timedelta(days=dias),
        ).select_related(
            'colaborador_responsable__usuario',
            'colaborador_responsable__usuario__perfil',
            'unidad',
        )

        n_ent = 0
        for entrega in entregas:
            colab = entrega.colaborador_responsable
            if not colab:
                continue

            dias_restantes = (entrega.fecha_fin - hoy).days

            try:
                perfil = colab.usuario.perfil
            except Exception:
                perfil, _ = PerfilUsuario.objects.get_or_create(usuario=colab.usuario)

            asunto = f'SIGMA: Entrega "{entrega.nombre_informe}" vence en {dias_restantes} día(s)'
            msg_sms = (
                f'SIGMA — Entrega "{entrega.nombre_informe}" vence '
                f'el {entrega.fecha_fin.strftime("%d/%m/%Y")}.'
            )[:160]
            context = {
                'entrega':        entrega,
                'dias_restantes': dias_restantes,
                'hoy':            hoy,
            }

            if not dry:
                canales = notificar_usuario(
                    perfil, asunto,
                    'core/email/recordatorio_entrega.html',
                    context, msg_sms,
                )
            else:
                canales = ['(dry-run)']

            self.stdout.write(
                f'  [entrega] "{entrega.nombre_informe}"'
                f' → {colab.usuario.username}'
                f' → {canales or ["(sin canales)"]}'
            )
            n_ent += 1
            total += 1

        self.stdout.write(f'  Total entregas: {n_ent}\n')

        # -- Resumen final --
        self.stdout.write(self.style.SUCCESS('=' * 55))
        self.stdout.write(
            self.style.SUCCESS(
                f'  Recordatorios procesados: {total}'
                + ('  [DRY RUN - nada enviado]' if dry else '')
            )
        )
        self.stdout.write(self.style.SUCCESS('=' * 55))
        logger.info('enviar_recordatorios: %d recordatorios procesados (dry=%s)', total, dry)
