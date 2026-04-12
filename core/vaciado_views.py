"""
SIGMA — Módulo de Vaciado de Información.

Permite a los encargados (admin/staff) crear formularios estructurados
que los colaboradores deben completar internamente. No es accesible
para el público externo.
"""

import json
import logging

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import admin_required, colaborador_required
from .models import (
    CampoVaciado,
    PlantillaVaciado,
    RespuestaVaciado,
    UnidadOrganizativa,
    ValorCampoVaciado,
)

logger = logging.getLogger(__name__)

ITEMS_POR_PAGINA = 20


# ============================================================
# VISTAS DEL ENCARGADO (admin / staff)
# ============================================================

@admin_required
def lista_vaciados(request):
    """Lista todas las plantillas de vaciado con su progreso."""
    plantillas = (
        PlantillaVaciado.objects
        .select_related('creado_por')
        .prefetch_related('unidades_especificas')
        .order_by('-fecha_creacion')
    )

    # Filtros
    estado = request.GET.get('estado', 'todos')
    if estado == 'activos':
        plantillas = plantillas.filter(activo=True)
    elif estado == 'inactivos':
        plantillas = plantillas.filter(activo=False)

    paginator = Paginator(plantillas, ITEMS_POR_PAGINA)
    page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'core/vaciado/lista.html', {
        'page': page,
        'estado_filtro': estado,
        'total': plantillas.count(),
    })


@admin_required
def crear_vaciado(request):
    """Crea una nueva plantilla de vaciado con sus campos."""
    unidades = UnidadOrganizativa.activos.all().order_by('nivel', 'nombre')

    if request.method == 'POST':
        titulo = request.POST.get('titulo', '').strip()
        descripcion = request.POST.get('descripcion', '').strip()
        instrucciones = request.POST.get('instrucciones', '').strip()
        fecha_limite_raw = request.POST.get('fecha_limite', '').strip()
        dirigido_a_todas = request.POST.get('dirigido_a_todas') == '1'
        permite_borrador = request.POST.get('permite_borrador') == '1'
        unidades_ids = request.POST.getlist('unidades_especificas')

        # Validación básica
        if not titulo:
            messages.error(request, 'El título es obligatorio.')
            return render(request, 'core/vaciado/crear.html', {'unidades': unidades})

        fecha_limite = None
        if fecha_limite_raw:
            try:
                from datetime import date
                fecha_limite = date.fromisoformat(fecha_limite_raw)
            except ValueError:
                messages.error(request, 'Formato de fecha inválido.')
                return render(request, 'core/vaciado/crear.html', {'unidades': unidades})

        plantilla = PlantillaVaciado.objects.create(
            titulo=titulo,
            descripcion=descripcion,
            instrucciones=instrucciones,
            creado_por=request.user,
            activo=True,
            fecha_limite=fecha_limite,
            dirigido_a_todas=dirigido_a_todas,
            permite_borrador=permite_borrador,
        )

        if not dirigido_a_todas and unidades_ids:
            plantilla.unidades_especificas.set(
                UnidadOrganizativa.objects.filter(id__in=unidades_ids)
            )

        # Campos dinámicos enviados como JSON
        campos_json = request.POST.get('campos_json', '[]')
        try:
            campos_data = json.loads(campos_json)
        except json.JSONDecodeError:
            campos_data = []

        for orden, campo in enumerate(campos_data):
            CampoVaciado.objects.create(
                plantilla=plantilla,
                etiqueta=campo.get('etiqueta', '').strip(),
                tipo=campo.get('tipo', 'texto'),
                requerido=campo.get('requerido', False),
                opciones=campo.get('opciones', []),
                texto_ayuda=campo.get('texto_ayuda', '').strip(),
                orden=orden,
            )

        messages.success(request, f'Vaciado "{plantilla.titulo}" creado correctamente.')
        logger.info('Vaciado "%s" creado por %s', plantilla.titulo, request.user)
        return redirect('detalle_vaciado', pk=plantilla.pk)

    return render(request, 'core/vaciado/crear.html', {'unidades': unidades})


@admin_required
def editar_vaciado(request, pk):
    """Edita metadatos y campos de una plantilla existente."""
    plantilla = get_object_or_404(PlantillaVaciado, pk=pk)
    unidades = UnidadOrganizativa.activos.all().order_by('nivel', 'nombre')

    # No permitir editar si ya hay respuestas enviadas
    tiene_respuestas_enviadas = plantilla.respuestas.filter(estado='enviado').exists()

    if request.method == 'POST':
        if tiene_respuestas_enviadas:
            messages.error(
                request,
                'No se puede editar una plantilla con respuestas ya enviadas.',
            )
            return redirect('detalle_vaciado', pk=pk)

        plantilla.titulo = request.POST.get('titulo', plantilla.titulo).strip()
        plantilla.descripcion = request.POST.get('descripcion', '').strip()
        plantilla.instrucciones = request.POST.get('instrucciones', '').strip()
        plantilla.dirigido_a_todas = request.POST.get('dirigido_a_todas') == '1'
        plantilla.permite_borrador = request.POST.get('permite_borrador') == '1'
        plantilla.activo = request.POST.get('activo') == '1'

        fecha_limite_raw = request.POST.get('fecha_limite', '').strip()
        if fecha_limite_raw:
            try:
                from datetime import date
                plantilla.fecha_limite = date.fromisoformat(fecha_limite_raw)
            except ValueError:
                messages.error(request, 'Formato de fecha inválido.')

        # Guardar sin pasar por full_clean de fecha (ya existe)
        PlantillaVaciado.objects.filter(pk=pk).update(
            titulo=plantilla.titulo,
            descripcion=plantilla.descripcion,
            instrucciones=plantilla.instrucciones,
            dirigido_a_todas=plantilla.dirigido_a_todas,
            permite_borrador=plantilla.permite_borrador,
            activo=plantilla.activo,
            fecha_limite=plantilla.fecha_limite,
        )

        unidades_ids = request.POST.getlist('unidades_especificas')
        if not plantilla.dirigido_a_todas:
            plantilla.unidades_especificas.set(
                UnidadOrganizativa.objects.filter(id__in=unidades_ids)
            )
        else:
            plantilla.unidades_especificas.clear()

        # Reemplazar campos si se enviaron
        campos_json = request.POST.get('campos_json', '')
        if campos_json:
            try:
                campos_data = json.loads(campos_json)
                plantilla.campos.all().delete()
                for orden, campo in enumerate(campos_data):
                    CampoVaciado.objects.create(
                        plantilla=plantilla,
                        etiqueta=campo.get('etiqueta', '').strip(),
                        tipo=campo.get('tipo', 'texto'),
                        requerido=campo.get('requerido', False),
                        opciones=campo.get('opciones', []),
                        texto_ayuda=campo.get('texto_ayuda', '').strip(),
                        orden=orden,
                    )
            except json.JSONDecodeError:
                messages.error(request, 'Error al procesar los campos del formulario.')

        messages.success(request, 'Vaciado actualizado correctamente.')
        return redirect('detalle_vaciado', pk=pk)

    campos_list = list(
        plantilla.campos.values(
            'etiqueta', 'tipo', 'requerido', 'opciones', 'texto_ayuda', 'orden'
        )
    )
    unidades_asignadas = list(
        plantilla.unidades_especificas.values_list('id', flat=True)
    )

    return render(request, 'core/vaciado/crear.html', {
        'plantilla': plantilla,
        'unidades': unidades,
        'unidades_asignadas': unidades_asignadas,
        'campos_json': json.dumps(campos_list),
        'tiene_respuestas_enviadas': tiene_respuestas_enviadas,
        'editando': True,
    })


@admin_required
def detalle_vaciado(request, pk):
    """Vista del encargado: progreso y respuestas de una plantilla."""
    plantilla = get_object_or_404(
        PlantillaVaciado.objects.prefetch_related('campos', 'unidades_especificas'),
        pk=pk,
    )

    respuestas = (
        plantilla.respuestas
        .select_related('unidad', 'respondido_por')
        .order_by('-fecha_actualizacion')
    )

    # Unidades que aún no han respondido
    ids_respondidas = respuestas.values_list('unidad_id', flat=True)
    unidades_pendientes = (
        plantilla.get_unidades_destinatarias()
        .exclude(id__in=ids_respondidas)
    )

    progreso = plantilla.get_progreso()

    return render(request, 'core/vaciado/detalle.html', {
        'plantilla': plantilla,
        'respuestas': respuestas,
        'unidades_pendientes': unidades_pendientes,
        'progreso': progreso,
    })


@admin_required
def ver_respuesta_vaciado(request, respuesta_id):
    """Vista detallada de una respuesta individual."""
    respuesta = get_object_or_404(
        RespuestaVaciado.objects
        .select_related('plantilla', 'unidad', 'respondido_por')
        .prefetch_related('valores__campo'),
        pk=respuesta_id,
    )
    return render(request, 'core/vaciado/ver_respuesta.html', {
        'respuesta': respuesta,
    })


@admin_required
@require_POST
def cambiar_estado_vaciado(request, pk):
    """Activa o desactiva una plantilla de vaciado (toggle)."""
    plantilla = get_object_or_404(PlantillaVaciado, pk=pk)
    plantilla.activo = not plantilla.activo
    PlantillaVaciado.objects.filter(pk=pk).update(activo=plantilla.activo)
    estado = 'activado' if plantilla.activo else 'desactivado'
    messages.success(request, f'Vaciado "{plantilla.titulo}" {estado}.')
    return redirect('lista_vaciados')


# ============================================================
# VISTAS DEL COLABORADOR
# ============================================================

@colaborador_required
def mis_vaciados(request):
    """Lista los vaciados pendientes y completados del colaborador."""
    colaborador = request.user.colaborador
    unidad = getattr(colaborador, 'unidad', None)

    if unidad is None:
        messages.error(request, 'Tu cuenta no tiene una unidad asignada.')
        return redirect('home')

    # Plantillas activas dirigidas a esta unidad
    plantillas_activas = PlantillaVaciado.objects.filter(activo=True).filter(
        Q(dirigido_a_todas=True) | Q(unidades_especificas=unidad)
    ).distinct()

    # Respuestas existentes de esta unidad
    respuestas_dict = {
        r.plantilla_id: r
        for r in RespuestaVaciado.objects.filter(
            plantilla__in=plantillas_activas, unidad=unidad
        )
    }

    vaciados = []
    for plantilla in plantillas_activas:
        respuesta = respuestas_dict.get(plantilla.pk)
        vaciados.append({
            'plantilla': plantilla,
            'respuesta': respuesta,
            'estado': respuesta.estado if respuesta else 'pendiente',
        })

    return render(request, 'core/vaciado/mis_vaciados.html', {
        'vaciados': vaciados,
        'unidad': unidad,
    })


@colaborador_required
def responder_vaciado(request, pk):
    """Permite al colaborador completar o continuar un vaciado."""
    plantilla = get_object_or_404(
        PlantillaVaciado.objects.prefetch_related('campos'),
        pk=pk,
        activo=True,
    )
    colaborador = request.user.colaborador
    unidad = getattr(colaborador, 'unidad', None)

    if unidad is None:
        messages.error(request, 'Tu cuenta no tiene una unidad asignada.')
        return redirect('mis_vaciados')

    # Verificar que esta unidad es destinataria
    if not plantilla.dirigido_a_todas:
        if not plantilla.unidades_especificas.filter(pk=unidad.pk).exists():
            messages.error(request, 'Este vaciado no está dirigido a tu unidad.')
            return redirect('mis_vaciados')

    # Obtener o crear borrador
    respuesta, _ = RespuestaVaciado.objects.get_or_create(
        plantilla=plantilla,
        unidad=unidad,
        defaults={'respondido_por': request.user, 'estado': 'borrador'},
    )

    # No permitir editar si ya fue enviado
    if respuesta.estado == 'enviado':
        messages.info(request, 'Ya enviaste este vaciado. No puedes modificarlo.')
        return redirect('mis_vaciados')

    campos = plantilla.campos.order_by('orden')

    # Valores existentes (borrador guardado)
    valores_guardados = {
        v.campo_id: v
        for v in respuesta.valores.select_related('campo').all()
    }

    if request.method == 'POST':
        accion = request.POST.get('accion', 'borrador')  # 'borrador' o 'enviar'
        errores = []

        for campo in campos:
            valor_obj = valores_guardados.get(campo.pk)

            if campo.tipo == 'archivo':
                archivo = request.FILES.get(f'campo_{campo.pk}')
                if archivo:
                    if valor_obj:
                        valor_obj.valor_archivo = archivo
                        valor_obj.save()
                    else:
                        ValorCampoVaciado.objects.create(
                            respuesta=respuesta,
                            campo=campo,
                            valor_archivo=archivo,
                        )
                elif campo.requerido and accion == 'enviar' and not valor_obj:
                    errores.append(f'"{campo.etiqueta}" es obligatorio.')
            else:
                valor_texto = request.POST.get(f'campo_{campo.pk}', '').strip()
                if campo.requerido and accion == 'enviar' and not valor_texto:
                    errores.append(f'"{campo.etiqueta}" es obligatorio.')
                    continue

                if valor_obj:
                    valor_obj.valor_texto = valor_texto
                    valor_obj.save()
                else:
                    ValorCampoVaciado.objects.create(
                        respuesta=respuesta,
                        campo=campo,
                        valor_texto=valor_texto,
                    )

        if errores:
            for error in errores:
                messages.error(request, error)
        elif accion == 'enviar':
            respuesta.enviar()
            messages.success(request, 'Vaciado enviado correctamente.')
            logger.info(
                'Vaciado "%s" enviado por %s (unidad: %s)',
                plantilla.titulo, request.user, unidad,
            )
            return redirect('mis_vaciados')
        else:
            messages.success(request, 'Borrador guardado.')

        # Recargar valores guardados
        valores_guardados = {
            v.campo_id: v
            for v in respuesta.valores.select_related('campo').all()
        }

    # Construir contexto de campos con sus valores actuales
    campos_con_valor = []
    for campo in campos:
        valor_obj = valores_guardados.get(campo.pk)
        campos_con_valor.append({
            'campo': campo,
            'valor': valor_obj.valor_texto if valor_obj else '',
            'archivo': valor_obj.valor_archivo if valor_obj else None,
        })

    return render(request, 'core/vaciado/responder.html', {
        'plantilla': plantilla,
        'respuesta': respuesta,
        'campos_con_valor': campos_con_valor,
        'unidad': unidad,
    })

