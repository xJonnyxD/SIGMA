"""
SIGMA v2 — Vistas de autenticación mejoradas.

Incluye:
- Login con rate limiting (5 intentos por IP cada 5 min)
- Configuración de 2FA TOTP (opcional para colaboradores, recomendado para admins)
"""

import io
import base64

from django.contrib.auth.views import LoginView
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_ratelimit.decorators import ratelimit


# ============================================================
# LOGIN CON RATE LIMITING
# ============================================================

@method_decorator(
    ratelimit(key='ip', rate='5/5m', method=['POST'], block=True),
    name='dispatch'
)
class SigmaLoginView(LoginView):
    """
    Vista de login con protección brute-force.
    Bloquea la IP después de 5 intentos fallidos en 5 minutos.
    """
    template_name = 'registration/login.html'

    def dispatch(self, request, *args, **kwargs):
        # Si fue bloqueado por ratelimit, django-ratelimit devuelve 403.
        # Aquí podemos personalizar el mensaje antes de que llegue al template.
        return super().dispatch(request, *args, **kwargs)

    def form_invalid(self, form):
        # Se puede registrar el intento fallido si se quiere auditoría
        return super().form_invalid(form)


# ============================================================
# CONFIGURACIÓN DE 2FA TOTP
# ============================================================

@login_required
@never_cache
def setup_2fa(request):
    """
    Página de configuración de 2FA TOTP.
    Genera un QR para escanear con Google Authenticator / FreeOTP.
    """
    try:
        from django_otp.plugins.otp_totp.models import TOTPDevice
        import qrcode
        from PIL import Image
    except ImportError:
        messages.error(request, 'Módulo de 2FA no disponible. Contacta al administrador.')
        return redirect('mi_perfil')

    dispositivos = TOTPDevice.objects.filter(user=request.user, confirmed=True)
    dispositivo_activo = dispositivos.first()

    qr_base64 = None
    nuevo_dispositivo = None

    if request.method == 'POST':
        accion = request.POST.get('accion')

        if accion == 'generar':
            # Eliminar dispositivos no confirmados anteriores
            TOTPDevice.objects.filter(user=request.user, confirmed=False).delete()
            # Crear nuevo dispositivo pendiente de confirmación
            nuevo_dispositivo = TOTPDevice.objects.create(
                user=request.user,
                name=f'SIGMA — {request.user.username}',
                confirmed=False,
            )
            # Generar QR
            qr_url = nuevo_dispositivo.config_url
            qr_img = qrcode.make(qr_url)
            buffer = io.BytesIO()
            qr_img.save(buffer, format='PNG')
            qr_base64 = base64.b64encode(buffer.getvalue()).decode()
            request.session['totp_device_id'] = nuevo_dispositivo.pk

        elif accion == 'confirmar':
            token = request.POST.get('token', '').strip()
            device_id = request.session.get('totp_device_id')
            if device_id:
                try:
                    dispositivo = TOTPDevice.objects.get(pk=device_id, user=request.user, confirmed=False)
                    if dispositivo.verify_token(token):
                        dispositivo.confirmed = True
                        dispositivo.save()
                        # Eliminar otros dispositivos activos del usuario
                        TOTPDevice.objects.filter(user=request.user, confirmed=True).exclude(pk=dispositivo.pk).delete()
                        del request.session['totp_device_id']
                        messages.success(request, '2FA activado correctamente. Tu cuenta ahora requiere verificación TOTP.')
                        return redirect('mi_perfil')
                    else:
                        messages.error(request, 'Código incorrecto. Verifica la hora de tu dispositivo e intenta de nuevo.')
                except TOTPDevice.DoesNotExist:
                    messages.error(request, 'Dispositivo no encontrado. Genera uno nuevo.')
            else:
                messages.error(request, 'Sesión expirada. Genera el QR nuevamente.')

        elif accion == 'desactivar':
            if not request.user.is_superuser:
                TOTPDevice.objects.filter(user=request.user).delete()
                messages.success(request, '2FA desactivado.')
            else:
                messages.warning(request, 'Los superadministradores no pueden desactivar el 2FA.')
            return redirect('mi_perfil')

    # Cargar dispositivo pendiente si existe en sesión
    device_id = request.session.get('totp_device_id')
    if device_id and not nuevo_dispositivo:
        try:
            pendiente = TOTPDevice.objects.get(pk=device_id, user=request.user, confirmed=False)
            qr_url = pendiente.config_url
            qr_img = qrcode.make(qr_url)
            buffer = io.BytesIO()
            qr_img.save(buffer, format='PNG')
            qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        except TOTPDevice.DoesNotExist:
            pass

    return render(request, 'core/perfil/setup_2fa.html', {
        'dispositivo_activo': dispositivo_activo,
        'qr_base64': qr_base64,
        'tiene_2fa': dispositivo_activo is not None,
    })
