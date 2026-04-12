"""
SIGMA — Gestión de la Estructura Organizativa.

Permite a los administradores crear, editar, mover y eliminar
unidades organizativas del árbol institucional.
"""

import logging

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import admin_required
from .models import Colaborador, UnidadOrganizativa

logger = logging.getLogger(__name__)


# ─── helpers ────────────────────────────────────────────────────────────────

def _arbol_plano():
    """
    Devuelve todas las unidades en orden jerárquico (BFS)
    como lista de dicts {unidad, indent} para renderizado.
    """
    todas = {u.pk: u for u in UnidadOrganizativa.objects.select_related('padre', 'responsable__usuario')}
    raices = [u for u in todas.values() if u.padre_id is None]
    raices.sort(key=lambda u: (u.nivel, u.nombre))

    resultado = []

    def _visitar(nodo, indent):
        resultado.append({'unidad': nodo, 'indent': indent})
        hijas = sorted(
            [u for u in todas.values() if u.padre_id == nodo.pk],
            key=lambda u: u.nombre,
        )
        for h in hijas:
            _visitar(h, indent + 1)

    for raiz in raices:
        _visitar(raiz, 0)

    return resultado


def _unidades_para_select(excluir_pk=None):
    """Lista plana de unidades para el <select> de padre, con indentación textual."""
    items = []
    for entry in _arbol_plano():
        u = entry['unidad']
        if excluir_pk and u.pk == excluir_pk:
            continue
        prefijo = '— ' * entry['indent']
        items.append({'pk': u.pk, 'label': f"{prefijo}{u.nombre}", 'tipo': u.get_tipo_display()})
    return items


# ─── vistas ─────────────────────────────────────────────────────────────────

@admin_required
def lista_estructura(request):
    """Árbol completo de la estructura organizativa."""
    arbol = _arbol_plano()
    total = UnidadOrganizativa.objects.count()
    activos = UnidadOrganizativa.objects.filter(activo=True).count()
    return render(request, 'core/estructura/lista.html', {
        'arbol': arbol,
        'total': total,
        'activos': activos,
    })


@admin_required
def crear_unidad(request):
    """Crea una nueva unidad organizativa."""
    padres = _unidades_para_select()

    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        if not nombre:
            messages.error(request, 'El nombre es obligatorio.')
            return render(request, 'core/estructura/form.html', {
                'padres': padres,
                'tipos': UnidadOrganizativa.TIPO_UNIDAD,
            })

        padre_id = request.POST.get('padre') or None
        padre = None
        if padre_id:
            padre = get_object_or_404(UnidadOrganizativa, pk=padre_id)

        with transaction.atomic():
            unidad = UnidadOrganizativa(
                nombre=nombre,
                codigo=request.POST.get('codigo', '').strip(),
                tipo=request.POST.get('tipo', 'unidad'),
                padre=padre,
                descripcion=request.POST.get('descripcion', '').strip(),
                activo=request.POST.get('activo') == '1',
            )
            unidad.save()

        messages.success(request, f'Unidad "{unidad.nombre}" creada.')
        logger.info('Unidad "%s" creada por %s', unidad.nombre, request.user)
        return redirect('lista_estructura')

    return render(request, 'core/estructura/form.html', {
        'padres': padres,
        'tipos': UnidadOrganizativa.TIPO_UNIDAD,
    })


@admin_required
def editar_unidad(request, pk):
    """Edita una unidad existente (incluye mover a otro padre)."""
    unidad = get_object_or_404(UnidadOrganizativa, pk=pk)
    padres = _unidades_para_select(excluir_pk=pk)

    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        if not nombre:
            messages.error(request, 'El nombre es obligatorio.')
            return render(request, 'core/estructura/form.html', {
                'unidad': unidad,
                'padres': padres,
                'tipos': UnidadOrganizativa.TIPO_UNIDAD,
                'editando': True,
            })

        padre_id = request.POST.get('padre') or None
        padre = None
        if padre_id:
            padre = get_object_or_404(UnidadOrganizativa, pk=int(padre_id))

        unidad.nombre = nombre
        unidad.codigo = request.POST.get('codigo', '').strip()
        unidad.tipo = request.POST.get('tipo', unidad.tipo)
        unidad.padre = padre
        unidad.descripcion = request.POST.get('descripcion', '').strip()
        unidad.activo = request.POST.get('activo') == '1'

        try:
            with transaction.atomic():
                unidad.save()
            messages.success(request, f'Unidad "{unidad.nombre}" actualizada.')
            logger.info('Unidad "%s" (pk=%s) editada por %s', unidad.nombre, pk, request.user)
        except Exception as e:
            messages.error(request, f'Error al guardar: {e}')

        return redirect('lista_estructura')

    return render(request, 'core/estructura/form.html', {
        'unidad': unidad,
        'padres': padres,
        'tipos': UnidadOrganizativa.TIPO_UNIDAD,
        'editando': True,
    })


@admin_required
@require_POST
def eliminar_unidad(request, pk):
    """
    Elimina una unidad. Bloquea si tiene hijas activas o colaboradores.
    """
    unidad = get_object_or_404(UnidadOrganizativa, pk=pk)

    hijas = unidad.hijas.filter(activo=True).count()
    colaboradores = Colaborador.objects.filter(unidad=unidad).count()

    if hijas:
        messages.error(
            request,
            f'No se puede eliminar "{unidad.nombre}": tiene {hijas} unidad(es) hija(s) activa(s). '
            'Elimínalas o muévelas primero.',
        )
        return redirect('lista_estructura')

    if colaboradores:
        messages.error(
            request,
            f'No se puede eliminar "{unidad.nombre}": tiene {colaboradores} colaborador(es) asignado(s). '
            'Reasígnalos primero.',
        )
        return redirect('lista_estructura')

    nombre = unidad.nombre
    unidad.delete()
    messages.success(request, f'Unidad "{nombre}" eliminada.')
    logger.info('Unidad "%s" (pk=%s) eliminada por %s', nombre, pk, request.user)
    return redirect('lista_estructura')
