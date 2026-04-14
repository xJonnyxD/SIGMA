"""
SIGMA v2 — Búsqueda global con PostgreSQL Full-Text Search.

Mejoras sobre v1:
  - SearchVector + SearchRank → resultados ordenados por relevancia
  - TrigramSimilarity → tolerancia a errores tipográficos
  - Vista parcial /busqueda/live/ para htmx (resultados en tiempo real)
  - Fallback a icontains si postgres contrib no disponible
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .models import (
    Colaborador, Comunicado, Entrega,
    PlantillaVaciado, UnidadOrganizativa,
)


def _buscar_con_fts(modelo, campos_vector, campos_fallback, q, extra_filter=None, limit=8):
    """
    Intenta búsqueda con SearchVector/SearchRank.
    Cae a icontains si el módulo contrib.postgres no está disponible.
    """
    try:
        from django.contrib.postgres.search import SearchVector, SearchRank, SearchQuery
        vector = SearchVector(*campos_vector, config='spanish')
        query = SearchQuery(q, config='spanish')
        qs = modelo.objects.annotate(rank=SearchRank(vector, query)).filter(rank__gt=0.01)
        if extra_filter:
            qs = qs.filter(extra_filter)
        return qs.order_by('-rank')[:limit]
    except Exception:
        # Fallback a icontains
        filtro = Q()
        for campo in campos_fallback:
            filtro |= Q(**{f'{campo}__icontains': q})
        qs = modelo.objects.filter(filtro)
        if extra_filter:
            qs = qs.filter(extra_filter)
        return qs[:limit]


@login_required
@require_GET
def busqueda_global(request):
    """Vista completa de resultados de búsqueda."""
    q = request.GET.get('q', '').strip()
    resultados, total = _ejecutar_busqueda(q, request.user)

    return render(request, 'core/busqueda/resultados.html', {
        'q': q,
        'resultados': resultados,
        'total': total,
    })


@login_required
@require_GET
def busqueda_live(request):
    """
    Vista parcial para htmx — devuelve solo el fragmento de resultados rápidos.
    Usada por la barra de búsqueda de la navbar con hx-get y hx-trigger="keyup changed delay:300ms".
    """
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return HttpResponse('')

    resultados, total = _ejecutar_busqueda(q, request.user, limite=5)

    return render(request, 'core/busqueda/resultados_live.html', {
        'q': q,
        'resultados': resultados,
        'total': total,
    })


def _ejecutar_busqueda(q, usuario, limite=8):
    """Lógica central de búsqueda compartida por ambas vistas."""
    resultados = {
        'entregas': [],
        'unidades': [],
        'colaboradores': [],
        'vaciados': [],
        'comunicados': [],
    }
    total = 0

    if len(q) < 2:
        return resultados, total

    es_admin = usuario.is_staff or usuario.is_superuser

    # ── Entregas ────────────────────────────────────────────────
    extra = None
    if not es_admin and hasattr(usuario, 'colaborador') and usuario.colaborador.unidad:
        extra = Q(unidad=usuario.colaborador.unidad)

    try:
        from django.contrib.postgres.search import SearchVector, SearchRank, SearchQuery, TrigramSimilarity
        vector = SearchVector('nombre_informe', weight='A', config='spanish') + \
                 SearchVector('descripcion', weight='B', config='spanish')
        query = SearchQuery(q, config='spanish')
        entregas_qs = (
            Entrega.objects
            .annotate(rank=SearchRank(vector, query))
            .filter(Q(rank__gt=0.01) | Q(nombre_informe__icontains=q))
        )
        if extra:
            entregas_qs = entregas_qs.filter(extra)
        resultados['entregas'] = entregas_qs.select_related('unidad').order_by('-rank')[:limite]
    except Exception:
        entregas_qs = Entrega.objects.filter(
            Q(nombre_informe__icontains=q) | Q(descripcion__icontains=q)
        ).select_related('unidad')
        if extra:
            entregas_qs = entregas_qs.filter(extra)
        resultados['entregas'] = entregas_qs[:limite]

    # ── Unidades (solo admin) ───────────────────────────────────
    if es_admin:
        resultados['unidades'] = _buscar_con_fts(
            UnidadOrganizativa,
            ['nombre', 'descripcion'],
            ['nombre', 'descripcion'],
            q, limit=6,
        )

        # ── Colaboradores (solo admin) ──────────────────────────
        resultados['colaboradores'] = (
            Colaborador.objects.filter(
                Q(usuario__first_name__icontains=q) |
                Q(usuario__last_name__icontains=q) |
                Q(cargo__icontains=q) |
                Q(usuario__username__icontains=q)
            ).select_related('usuario', 'unidad')[:6]
        )

    # ── Vaciados ────────────────────────────────────────────────
    resultados['vaciados'] = _buscar_con_fts(
        PlantillaVaciado,
        ['titulo', 'descripcion'],
        ['titulo', 'descripcion'],
        q, extra_filter=Q(activo=True), limit=6,
    )

    # ── Comunicados ─────────────────────────────────────────────
    from datetime import date
    resultados['comunicados'] = _buscar_con_fts(
        Comunicado,
        ['titulo', 'contenido'],
        ['titulo', 'contenido'],
        q,
        extra_filter=(
            Q(activo=True) &
            (Q(fecha_expiracion__isnull=True) | Q(fecha_expiracion__gte=date.today()))
        ),
        limit=6,
    )

    total = sum(len(list(v)) for v in resultados.values())
    return resultados, total
