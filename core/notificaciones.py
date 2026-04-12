"""
SIGMA — Servicio unificado de notificaciones.

Canales soportados:
  - Email  : SMTP via Django (config en settings.py)
  - SMS    : Twilio REST API (opcional — requiere TWILIO_* en .env)
  - WhatsApp: Twilio WhatsApp API (opcional — requiere sandbox o cuenta aprobada)

Uso básico:
    from core.notificaciones import enviar_email, enviar_sms, notificar_usuario

    # Enviar solo email
    enviar_email('usuario@ejemplo.com', 'Asunto', 'core/email/recordatorio_evento.html', ctx)

    # Notificar según preferencias del usuario
    notificar_usuario(perfil, 'Asunto', 'template.html', ctx, msg_sms='Texto corto')
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags

logger = logging.getLogger('core')


# ─── Helpers internos ────────────────────────────────────────────────────────

def _twilio_client():
    """
    Retorna un cliente Twilio si las credenciales están configuradas.
    Retorna None si Twilio no está instalado o no está configurado.
    """
    try:
        from twilio.rest import Client
        sid   = getattr(settings, 'TWILIO_ACCOUNT_SID', '').strip()
        token = getattr(settings, 'TWILIO_AUTH_TOKEN',  '').strip()
        if sid and token:
            return Client(sid, token)
        logger.debug('Twilio: credenciales no configuradas en .env')
    except ImportError:
        logger.debug('Twilio: paquete no instalado (pip install twilio)')
    return None


def _from_number():
    return getattr(settings, 'TWILIO_FROM_NUMBER', '').strip()


# ─── API pública ─────────────────────────────────────────────────────────────

def enviar_email(destinatarios, asunto, template, context):
    """
    Envía un email HTML renderizado desde una plantilla Django.

    Args:
        destinatarios: str o lista de str con direcciones de correo.
        asunto:        Línea de asunto del email.
        template:      Ruta a la plantilla (ej: 'core/email/recordatorio_evento.html').
        context:       Diccionario de contexto para renderizar la plantilla.

    Returns:
        True si se envió correctamente, False en caso de error.
    """
    if isinstance(destinatarios, str):
        destinatarios = [destinatarios]
    destinatarios = [d.strip() for d in destinatarios if d and '@' in d]
    if not destinatarios:
        return False

    try:
        html_body = render_to_string(template, context)
        text_body = strip_tags(html_body)
        send_mail(
            subject=asunto,
            message=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=destinatarios,
            html_message=html_body,
            fail_silently=False,
        )
        logger.info('Email enviado a %s | Asunto: %s', destinatarios, asunto)
        return True
    except Exception as exc:
        logger.error('Error al enviar email a %s: %s', destinatarios, exc)
        return False


def enviar_sms(telefono, mensaje):
    """
    Envía un SMS vía Twilio.

    Args:
        telefono: Número en formato E.164 (ej: '+50312345678').
        mensaje:  Texto del SMS (máx 160 caracteres recomendado).

    Returns:
        True si se envió correctamente, False en caso de error.
    """
    if not telefono:
        return False
    client = _twilio_client()
    if not client:
        return False
    desde = _from_number()
    if not desde:
        logger.warning('SMS: TWILIO_FROM_NUMBER no configurado')
        return False
    try:
        msg = client.messages.create(body=mensaje, from_=desde, to=telefono)
        logger.info('SMS enviado a %s (SID: %s)', telefono, msg.sid)
        return True
    except Exception as exc:
        logger.error('Error al enviar SMS a %s: %s', telefono, exc)
        return False


def enviar_whatsapp(telefono, mensaje):
    """
    Envía un mensaje de WhatsApp vía Twilio WhatsApp API.

    Args:
        telefono: Número en formato E.164 (ej: '+50312345678').
                  NO incluir 'whatsapp:' — se añade automáticamente.
        mensaje:  Texto del mensaje.

    Returns:
        True si se envió correctamente, False en caso de error.
    """
    if not telefono:
        return False
    client = _twilio_client()
    if not client:
        return False
    desde = _from_number()
    if not desde:
        logger.warning('WhatsApp: TWILIO_FROM_NUMBER no configurado')
        return False
    # Normalizar números (quitar 'whatsapp:' si ya lo trae)
    tel_clean  = telefono.replace('whatsapp:', '')
    from_clean = desde.replace('whatsapp:', '')
    try:
        msg = client.messages.create(
            body=mensaje,
            from_=f'whatsapp:{from_clean}',
            to=f'whatsapp:{tel_clean}',
        )
        logger.info('WhatsApp enviado a %s (SID: %s)', telefono, msg.sid)
        return True
    except Exception as exc:
        logger.error('Error al enviar WhatsApp a %s: %s', telefono, exc)
        return False


def notificar_usuario(perfil, asunto, template, context, msg_sms=''):
    """
    Notifica a un usuario según sus preferencias de notificación.

    Lee perfil.notif_email, perfil.notif_sms, perfil.notif_whatsapp
    y perfil.telefono para decidir qué canales usar.

    Args:
        perfil:   Instancia de PerfilUsuario.
        asunto:   Asunto del email / fallback para SMS sin texto corto.
        template: Ruta a la plantilla de email.
        context:  Contexto para renderizar el email.
        msg_sms:  Texto corto para SMS/WhatsApp (máx 160 chars).
                  Si está vacío se usa el asunto.

    Returns:
        Lista con los canales que se usaron exitosamente.
        Ej: ['email', 'sms'] o [] si no se pudo enviar nada.
    """
    enviados     = []
    texto_corto  = (msg_sms or asunto)[:160]

    # Email
    if perfil.notif_email and perfil.usuario.email:
        ok = enviar_email(perfil.usuario.email, asunto, template, context)
        if ok:
            enviados.append('email')

    # SMS y WhatsApp (requieren teléfono configurado)
    tel = (perfil.telefono or '').strip()
    if tel:
        if perfil.notif_sms:
            ok = enviar_sms(tel, texto_corto)
            if ok:
                enviados.append('sms')

        if perfil.notif_whatsapp:
            ok = enviar_whatsapp(tel, texto_corto)
            if ok:
                enviados.append('whatsapp')
    elif perfil.notif_sms or perfil.notif_whatsapp:
        logger.warning(
            'Usuario %s tiene SMS/WA activo pero sin teléfono configurado',
            perfil.usuario.username,
        )

    return enviados
