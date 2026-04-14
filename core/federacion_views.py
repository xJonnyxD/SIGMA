"""
SIGMA v2 — Vistas del panel de Federación Inter-Institucional.
Permite gestionar entidades federadas y acuerdos de datos compartidos.
Solo accesible para super admins.
"""

from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .decorators import super_admin_required
from .models import EntidadFederada, AcuerdoFederacion, EventoFederado


@super_admin_required
def lista_federacion(request):
    """Panel principal de federación — lista todas las entidades conectadas."""
    entidades = EntidadFederada.objects.prefetch_related('acuerdos').order_by('nombre')
    eventos_recientes = EventoFederado.objects.select_related('entidad').order_by('-recibido_en')[:20]

    return render(request, 'core/federacion/lista.html', {
        'entidades': entidades,
        'eventos_recientes': eventos_recientes,
        'total_activas': entidades.filter(estado='activo').count(),
    })


@super_admin_required
def nueva_entidad_federada(request):
    """Formulario para agregar una nueva entidad federada."""
    import secrets
    import hashlib

    if request.method == 'POST':
        nombre   = request.POST.get('nombre', '').strip()
        url_base = request.POST.get('url_base', '').strip()
        descripcion = request.POST.get('descripcion', '').strip()

        if not nombre or not url_base:
            messages.error(request, 'Nombre y URL base son obligatorios.')
        else:
            # Generar API Key única
            api_key = secrets.token_hex(32)
            api_key_hash = hashlib.sha256(api_key.encode()).hexdigest()

            entidad = EntidadFederada.objects.create(
                nombre=nombre,
                url_base=url_base,
                descripcion=descripcion,
                api_key_hash=api_key_hash,
                configurado_por=request.user,
            )

            # Crear acuerdos básicos
            for tipo in ['entregas_publicas', 'estadisticas']:
                AcuerdoFederacion.objects.create(
                    entidad=entidad,
                    tipo_datos=tipo,
                    direccion='bidireccional',
                )

            messages.success(
                request,
                f'Entidad "{nombre}" agregada. '
                f'API Key (guárdala ahora, no se mostrará de nuevo): {api_key}'
            )
            return redirect('detalle_entidad_federada', pk=entidad.pk)

    return render(request, 'core/federacion/nueva.html', {})


@super_admin_required
def detalle_entidad_federada(request, pk):
    """Detalle de una entidad federada y sus acuerdos."""
    entidad = get_object_or_404(EntidadFederada, pk=pk)
    acuerdos = entidad.acuerdos.all()
    eventos = entidad.eventos.order_by('-recibido_en')[:50]

    return render(request, 'core/federacion/detalle.html', {
        'entidad': entidad,
        'acuerdos': acuerdos,
        'eventos': eventos,
    })


@super_admin_required
def revocar_federacion(request, pk):
    """Revoca (desactiva) el acceso de una entidad federada."""
    entidad = get_object_or_404(EntidadFederada, pk=pk)

    if request.method == 'POST':
        entidad.estado = 'revocado'
        entidad.save(update_fields=['estado'])
        messages.warning(request, f'Acceso de "{entidad.nombre}" revocado.')
        return redirect('lista_federacion')

    return render(request, 'core/federacion/confirmar_revocar.html', {'entidad': entidad})
