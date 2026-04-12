"""
SIGMA — Módulo de Comunicados / Circulares internas.

El encargado crea comunicados que los colaboradores ven al entrar.
Se registra quién los leyó y cuándo.
"""

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import admin_required
from .models import Comunicado, LecturaComunicado, UnidadOrganizativa
from .utils_auditoria import log_auditoria

logger = logging.getLogger(__name__)


def _comunicados_para_usuario(user):
    """Devuelve los comunicados vigentes y dirigidos al usuario."""
    from datetime import date

    unidad = None
    if hasattr(user, 'colaborador'):
        unidad = getattr(user.colaborador, 'unidad', None)

    filtro_unidad = Q(dirigido_a_todas=True)
    if unidad:
        filtro_unidad |= Q(unidades_especificas=unidad)

    return (
        Comunicado.objects
        .filter(activo=True)
        .filter(filtro_unidad)
        .filter(
            Q(fecha_expiracion__isnull=True) |
            Q(fecha_expiracion__gte=date.today())
        )
        .distinct()
        .order_by('-fijado', '-fecha_creacion')
    )


# ─── Vista principal (todos los usuarios) ───────────────────────────────────

@login_required
def lista_comunicados(request):
    """Mural de comunicados para el usuario actual."""
    comunicados_qs = _comunicados_para_usuario(request.user)

    # Marcar cuáles ya fueron leídos
    leidos_ids = set(
        LecturaComunicado.objects
        .filter(usuario=request.user)
        .values_list('comunicado_id', flat=True)
    )

    comunicados = []
    for c in comunicados_qs:
        comunicados.append({
            'comunicado': c,
            'leido': c.pk in leidos_ids,
        })

    return render(request, 'core/comunicados/lista.html', {
        'comunicados': comunicados,
        'total_no_leidos': sum(1 for c in comunicados if not c['leido']),
    })


@login_required
def detalle_comunicado(request, pk):
    """Detalle de un comunicado y marca como leído."""
    # Solo puede ver el comunicado si va dirigido a él
    comunicados_qs = _comunicados_para_usuario(request.user)
    comunicado = get_object_or_404(comunicados_qs, pk=pk)

    # Marcar como leído (idempotente)
    LecturaComunicado.objects.get_or_create(
        comunicado=comunicado,
        usuario=request.user,
    )

    total_lecturas = comunicado.lecturas.count()
    return render(request, 'core/comunicados/detalle.html', {
        'comunicado': comunicado,
        'total_lecturas': total_lecturas,
    })


# ─── Gestión (solo admin) ────────────────────────────────────────────────────

@admin_required
def admin_lista_comunicados(request):
    """Lista de todos los comunicados para el admin."""
    comunicados = Comunicado.objects.select_related('creado_por').order_by('-fijado', '-fecha_creacion')
    return render(request, 'core/comunicados/admin_lista.html', {
        'comunicados': comunicados,
    })


@admin_required
def crear_comunicado(request):
    """Crea un nuevo comunicado."""
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre')

    if request.method == 'POST':
        titulo = request.POST.get('titulo', '').strip()
        if not titulo:
            messages.error(request, 'El título es obligatorio.')
            return render(request, 'core/comunicados/form.html', {'unidades': unidades})

        from datetime import date
        fecha_exp_raw = request.POST.get('fecha_expiracion', '').strip()
        fecha_exp = None
        if fecha_exp_raw:
            try:
                fecha_exp = date.fromisoformat(fecha_exp_raw)
            except ValueError:
                messages.error(request, 'Formato de fecha inválido.')
                return render(request, 'core/comunicados/form.html', {'unidades': unidades})

        dirigido_a_todas = request.POST.get('dirigido_a_todas') == '1'

        comunicado = Comunicado.objects.create(
            titulo=titulo,
            contenido=request.POST.get('contenido', '').strip(),
            creado_por=request.user,
            activo=True,
            fijado=request.POST.get('fijado') == '1',
            fecha_expiracion=fecha_exp,
            dirigido_a_todas=dirigido_a_todas,
        )

        if request.FILES.get('archivo_adjunto'):
            comunicado.archivo_adjunto = request.FILES['archivo_adjunto']
            comunicado.save()

        if not dirigido_a_todas:
            ids = request.POST.getlist('unidades_especificas')
            comunicado.unidades_especificas.set(
                UnidadOrganizativa.objects.filter(pk__in=ids)
            )

        log_auditoria(request, 'crear', 'comunicados', f'Comunicado "{titulo}" creado')
        messages.success(request, f'Comunicado "{titulo}" publicado.')
        logger.info('Comunicado "%s" creado por %s', titulo, request.user)
        return redirect('admin_lista_comunicados')

    return render(request, 'core/comunicados/form.html', {'unidades': unidades})


@admin_required
def editar_comunicado(request, pk):
    """Edita un comunicado existente."""
    comunicado = get_object_or_404(Comunicado, pk=pk)
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre')
    unidades_asignadas = list(comunicado.unidades_especificas.values_list('id', flat=True))

    if request.method == 'POST':
        titulo = request.POST.get('titulo', '').strip()
        if not titulo:
            messages.error(request, 'El título es obligatorio.')
        else:
            from datetime import date
            fecha_exp_raw = request.POST.get('fecha_expiracion', '').strip()
            fecha_exp = comunicado.fecha_expiracion
            if fecha_exp_raw:
                try:
                    fecha_exp = date.fromisoformat(fecha_exp_raw)
                except ValueError:
                    messages.error(request, 'Formato de fecha inválido.')
                    fecha_exp = comunicado.fecha_expiracion
            elif not fecha_exp_raw:
                fecha_exp = None

            comunicado.titulo = titulo
            comunicado.contenido = request.POST.get('contenido', '').strip()
            comunicado.fijado = request.POST.get('fijado') == '1'
            comunicado.activo = request.POST.get('activo') == '1'
            comunicado.fecha_expiracion = fecha_exp
            comunicado.dirigido_a_todas = request.POST.get('dirigido_a_todas') == '1'

            if request.FILES.get('archivo_adjunto'):
                if comunicado.archivo_adjunto:
                    try:
                        comunicado.archivo_adjunto.delete(save=False)
                    except Exception:
                        pass
                comunicado.archivo_adjunto = request.FILES['archivo_adjunto']

            comunicado.save()

            if not comunicado.dirigido_a_todas:
                ids = request.POST.getlist('unidades_especificas')
                comunicado.unidades_especificas.set(
                    UnidadOrganizativa.objects.filter(pk__in=ids)
                )
            else:
                comunicado.unidades_especificas.clear()

            log_auditoria(request, 'editar', 'comunicados', f'Comunicado "{titulo}" editado')
            messages.success(request, 'Comunicado actualizado.')
            return redirect('admin_lista_comunicados')

    return render(request, 'core/comunicados/form.html', {
        'comunicado': comunicado,
        'unidades': unidades,
        'unidades_asignadas': unidades_asignadas,
        'editando': True,
    })


@admin_required
@require_POST
def eliminar_comunicado(request, pk):
    comunicado = get_object_or_404(Comunicado, pk=pk)
    titulo = comunicado.titulo
    comunicado.delete()
    log_auditoria(request, 'eliminar', 'comunicados', f'Comunicado "{titulo}" eliminado')
    messages.success(request, f'Comunicado "{titulo}" eliminado.')
    return redirect('admin_lista_comunicados')
