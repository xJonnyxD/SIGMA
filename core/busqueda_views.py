"""
SIGMA — Búsqueda global del sistema.

Busca en paralelo en: entregas, unidades, colaboradores,
vaciados y comunicados. Devuelve resultados agrupados.
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render

from .models import (
    Colaborador, Comunicado, Entrega,
    PlantillaVaciado, UnidadOrganizativa,
)


@login_required
def busqueda_global(request):
    q = request.GET.get('q', '').strip()

    resultados = {
        'entregas': [],
        'unidades': [],
        'colaboradores': [],
        'vaciados': [],
        'comunicados': [],
    }
    total = 0

    if len(q) >= 2:
        es_admin = request.user.is_staff or request.user.is_superuser

        # Entregas
        entregas_qs = Entrega.objects.filter(
            Q(nombre_informe__icontains=q) | Q(descripcion__icontains=q)
        ).select_related('unidad')
        if not es_admin:
            if hasattr(request.user, 'colaborador') and request.user.colaborador.unidad:
                entregas_qs = entregas_qs.filter(unidad=request.user.colaborador.unidad)
        resultados['entregas'] = entregas_qs[:8]

        # Unidades (solo admin)
        if es_admin:
            resultados['unidades'] = UnidadOrganizativa.objects.filter(
                Q(nombre__icontains=q) | Q(descripcion__icontains=q)
            )[:6]

            # Colaboradores (solo admin)
            resultados['colaboradores'] = Colaborador.objects.filter(
                Q(usuario__first_name__icontains=q) |
                Q(usuario__last_name__icontains=q) |
                Q(cargo__icontains=q) |
                Q(usuario__username__icontains=q)
            ).select_related('usuario', 'unidad')[:6]

        # Vaciados
        vaciados_qs = PlantillaVaciado.objects.filter(
            Q(titulo__icontains=q) | Q(descripcion__icontains=q),
            activo=True,
        )
        resultados['vaciados'] = vaciados_qs[:6]

        # Comunicados
        from datetime import date
        resultados['comunicados'] = Comunicado.objects.filter(
            Q(titulo__icontains=q) | Q(contenido__icontains=q),
            activo=True,
        ).filter(
            Q(fecha_expiracion__isnull=True) | Q(fecha_expiracion__gte=date.today())
        )[:6]

        total = sum(len(list(v)) for v in resultados.values())

    return render(request, 'core/busqueda/resultados.html', {
        'q': q,
        'resultados': resultados,
        'total': total,
    })
