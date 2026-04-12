# core/utils.py
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from .models import Colaborador, SolicitudPuntual, Entrega
from datetime import date, timedelta

def enviar_notificacion_solicitud(solicitud):
    """Envía correo a todos los colaboradores cuando hay nueva solicitud"""
    
    asunto = f"🔔 Nueva solicitud: {solicitud.titulo}"
    
    # Obtener destinatarios
    if solicitud.dirigido_a_todas:
        colaboradores = Colaborador.objects.filter(activo=True)
    else:
        colaboradores = Colaborador.objects.filter(
            unidad__in=solicitud.unidades_especificas.all(),
            activo=True
        )
    
    destinatarios = []
    for colab in colaboradores:
        if colab.usuario.email:
            destinatarios.append(colab.usuario.email)
    
    if not destinatarios:
        print("⚠️ No hay destinatarios con correo")
        return
    
    # Crear contenido del correo
    html_message = render_to_string('core/email/nueva_solicitud.html', {
        'solicitud': solicitud,
        'colaboradores': colaboradores
    })
    plain_message = strip_tags(html_message)
    
    # Enviar correo
    send_mail(
        asunto,
        plain_message,
        settings.DEFAULT_FROM_EMAIL,
        destinatarios,
        html_message=html_message,
        fail_silently=False,
    )
    
    print(f"✅ Correo enviado a {len(destinatarios)} destinatarios")


def enviar_recordatorios_entregas():
    """Envía recordatorios de entregas próximas a vencer"""
    
    # Entregas que vencen en los próximos 3 días
    hoy = date.today()
    fecha_limite = hoy + timedelta(days=3)
    
    solicitudes_proximas = SolicitudPuntual.objects.filter(
        fecha_limite__lte=fecha_limite,
        fecha_limite__gte=hoy,
        activa=True
    )
    
    for solicitud in solicitudes_proximas:
        if solicitud.dirigido_a_todas:
            colaboradores = Colaborador.objects.filter(activo=True)
        else:
            colaboradores = Colaborador.objects.filter(
                unidad__in=solicitud.unidades_especificas.all(),
                activo=True
            )
        
        destinatarios = [c.usuario.email for c in colaboradores if c.usuario.email]
        
        if destinatarios:
            html_message = render_to_string('core/email/recordatorio_entrega.html', {
                'solicitud': solicitud,
                'dias_restantes': (solicitud.fecha_limite - hoy).days
            })
            plain_message = strip_tags(html_message)
            
            send_mail(
                f"⏰ Recordatorio: {solicitud.titulo} vence pronto",
                plain_message,
                settings.DEFAULT_FROM_EMAIL,
                destinatarios,
                html_message=html_message,
                fail_silently=False,
            )
    
    print(f"✅ Recordatorios enviados para {solicitudes_proximas.count()} solicitudes")


def enviar_confirmacion_entrega(entrega):
    """Envía confirmación al colaborador que subió una entrega"""
    
    if not entrega.colaborador_responsable or not entrega.colaborador_responsable.usuario.email:
        return
    
    html_message = render_to_string('core/email/confirmacion_entrega.html', {
        'entrega': entrega
    })
    plain_message = strip_tags(html_message)
    
    send_mail(
        f"✅ Entrega recibida: {entrega.nombre_informe}",
        plain_message,
        settings.DEFAULT_FROM_EMAIL,
        [entrega.colaborador_responsable.usuario.email],
        html_message=html_message,
        fail_silently=False,
    )
    
    print(f"✅ Confirmación enviada a {entrega.colaborador_responsable.usuario.email}")
    