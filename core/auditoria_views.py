"""
SIGMA v2 — Vistas de auditoría global + verificación de integridad hash chain.
Solo accesibles para super admin.
"""

from django.core.paginator import Paginator
from django.shortcuts import render

from .decorators import super_admin_required
from .models import RegistroAuditoria


@super_admin_required
def lista_auditoria(request):
    """Log completo de acciones del sistema con filtros."""
    registros = RegistroAuditoria.objects.select_related('usuario').order_by('-fecha')

    # Filtros
    usuario_q = request.GET.get('usuario', '').strip()
    accion_q = request.GET.get('accion', '')
    modulo_q = request.GET.get('modulo', '')

    if usuario_q:
        registros = registros.filter(usuario__username__icontains=usuario_q)
    if accion_q:
        registros = registros.filter(accion=accion_q)
    if modulo_q:
        registros = registros.filter(modulo=modulo_q)

    paginator = Paginator(registros, 50)
    page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'core/auditoria/lista.html', {
        'page': page,
        'total': registros.count(),
        'acciones': RegistroAuditoria.ACCIONES,
        'modulos': RegistroAuditoria.MODULOS,
        'filtro_usuario': usuario_q,
        'filtro_accion': accion_q,
        'filtro_modulo': modulo_q,
    })


@super_admin_required
def verificar_integridad(request):
    """
    Recorre toda la cadena de hash de auditoría y muestra cuántos registros
    son válidos y si alguno fue alterado.
    """
    from .utils_auditoria import verificar_integridad_cadena

    resultado = None
    if request.method == 'POST':
        resultado = verificar_integridad_cadena()

    return render(request, 'core/auditoria/verificar_integridad.html', {
        'resultado': resultado,
    })
