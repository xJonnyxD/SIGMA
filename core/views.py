import json
import os
import io
from datetime import datetime, timedelta
from datetime import date as date_today
from collections import defaultdict

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib import messages
from django.db.models import Count, Q, Avg
from django.db.models.functions import (
    TruncMonth, TruncDay, TruncWeek, TruncYear, ExtractYear, ExtractWeekDay
)
from django.core.paginator import Paginator
from django.http import HttpResponse, FileResponse, JsonResponse
from django.utils import timezone

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from PIL import Image

from .models import (
    Entrega, UnidadOrganizativa, SolicitudPuntual,
    Colaborador, RespuestaSolicitudPuntual,
    RegistroAuditoria, DocumentoDrive,
)
from .forms import EntregaForm
from .decorators import admin_required, super_admin_required, colaborador_required, misma_unidad_required
from .utils_archivos import obtener_icono_archivo, obtener_color_archivo, formatear_tamano
from .utils_historial import registrar_historial, comparar_cambios
from .utils_auditoria import log_auditoria


def _build_qs(request, exclude=('page', 'page_p', 'page_r')):
    """Construye querystring preservando filtros, sin parámetros de paginación."""
    params = request.GET.copy()
    for key in exclude:
        params.pop(key, None)
    qs = params.urlencode()
    return f'&{qs}' if qs else ''


# ============================================================
# CONSTANTES
# ============================================================

MESES_POR_DEFECTO = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun']
DIAS_POR_DEFECTO = 180
TIPOS_PERIODICIDAD = ['mensual', 'trimestral', 'semestral', 'anual']
COLORES = ['#303845', '#4A5568', '#718096', '#A0AEC0', '#8E44AD', '#3498DB', '#E67E22', '#2E7D32']

# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def calcular_dias_restantes(solicitudes):
    hoy = date_today.today()
    for s in solicitudes:
        s.dias_restantes = (s.fecha_limite - hoy).days
    return solicitudes


def obtener_datos_graficos_meses(queryset, campo_fecha):
    hace_6_meses = timezone.now() - timedelta(days=DIAS_POR_DEFECTO)
    datos_por_mes = queryset.filter(
        **{f"{campo_fecha}__gte": hace_6_meses}
    ).annotate(
        mes=TruncMonth(campo_fecha)
    ).values('mes').annotate(
        total=Count('id')
    ).order_by('mes')

    meses = [item['mes'].strftime('%b %Y') for item in datos_por_mes if item['mes']]
    totales = [item['total'] for item in datos_por_mes]

    if not meses:
        meses = MESES_POR_DEFECTO
        totales = [0, 0, 0, 0, 0, 0]

    return meses, totales


def calcular_tiempos_respuesta():
    respuestas = RespuestaSolicitudPuntual.objects.select_related('solicitud').all()
    hace_6_meses = timezone.now() - timedelta(days=DIAS_POR_DEFECTO)
    respuestas_recientes = [r for r in respuestas if r.fecha_entrega >= hace_6_meses]

    if not respuestas_recientes:
        return MESES_POR_DEFECTO, [0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0]

    respuestas_por_mes = defaultdict(lambda: {'total_dias': 0.0, 'cantidad': 0})

    for r in respuestas_recientes:
        delta = r.fecha_entrega - r.solicitud.fecha_creacion
        dias = delta.total_seconds() / 86400
        mes_key = r.fecha_entrega.strftime('%b %Y')
        respuestas_por_mes[mes_key]['total_dias'] += dias
        respuestas_por_mes[mes_key]['cantidad'] += 1

    meses_ordenados = sorted(
        respuestas_por_mes.keys(),
        key=lambda x: datetime.strptime(x, '%b %Y')
    )

    meses_respuesta, promedios_respuesta, totales_respuesta = [], [], []
    for mes in meses_ordenados:
        meses_respuesta.append(mes)
        datos = respuestas_por_mes[mes]
        promedio = datos['total_dias'] / datos['cantidad'] if datos['cantidad'] > 0 else 0
        promedios_respuesta.append(round(promedio, 1))
        totales_respuesta.append(datos['cantidad'])

    return meses_respuesta, promedios_respuesta, totales_respuesta


def contexto_graficos_vacio():
    año_actual = str(timezone.now().year)
    return {
        'periodos': json.dumps([]),
        'totales_entregas': json.dumps([]),
        'totales_solicitudes': json.dumps([]),
        'totales_respuestas': json.dumps([]),
        'unidades_nombres': json.dumps([]),
        'unidades_totales': json.dumps([]),
        'tipos_periodicidad': json.dumps(TIPOS_PERIODICIDAD),
        'conteos_periodicidad': json.dumps([0, 0, 0, 0]),
        'publicos': 0,
        'privados': 0,
        'promedio_respuesta_global': 0,
        'periodo_seleccionado': 'mes',
        'fecha_inicio': '',
        'fecha_fin': '',
        'años': json.dumps([]),
        'entregas_por_año': json.dumps([]),
        'año_seleccionado': año_actual,
        'años_disponibles': [int(año_actual)],
        'meses_año': json.dumps([]),
        'totales_mes_año': json.dumps([]),
        'datos_apilados': {},
        'unidades_radar': json.dumps([]),
        'entregas_radar': json.dumps([]),
        'datos_dispersion': json.dumps([]),
        'dias_semana': json.dumps(['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb']),
        'calor_datos': json.dumps([0, 0, 0, 0, 0, 0, 0]),
        'total_entregas': 0,
        'total_solicitudes': 0,
        'total_respuestas': 0,
        'total_unidades': 0,
    }


# ============================================================
# HOME - PÁGINA DE INICIO PÚBLICA
# ============================================================

def home(request):
    """Página de inicio pública con formulario de login integrado"""
    if request.user.is_authenticated:
        return redirect('visor_maestro')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            auth_login(request, user)
            log_auditoria(request, 'login', 'auth', f'Inicio de sesión: {username}')
            return redirect('visor_maestro')
        else:
            error = True

    return render(request, 'core/home.html', {'error': error})


# ============================================================
# LOGOUT
# ============================================================

def cerrar_sesion(request):
    """Cierra la sesión del usuario"""
    log_auditoria(request, 'logout', 'auth', f'Cierre de sesión: {request.user.username}')
    auth_logout(request)
    messages.success(request, '✅ Sesión cerrada correctamente')
    return redirect('home')


# ============================================================
# VISTAS PRINCIPALES
# ============================================================

@admin_required
def visor_maestro(request):
    periodo = request.GET.get('periodo', 'todos')
    visibilidad = request.GET.get('visibilidad', 'todos')

    entregas = Entrega.objects.all()
    if periodo != 'todos':
        entregas = entregas.filter(periodicidad=periodo)
    if visibilidad != 'todos':
        entregas = entregas.filter(visibilidad=visibilidad)

    stats = {
        'total_entregas': Entrega.objects.count(),
        'total_unidades': UnidadOrganizativa.objects.count(),
        'total_solicitudes': SolicitudPuntual.objects.filter(activa=True).count(),
        'total_respuestas': RespuestaSolicitudPuntual.objects.count(),
        'entregas_mensuales': Entrega.objects.filter(periodicidad='mensual').count(),
        'entregas_trimestrales': Entrega.objects.filter(periodicidad='trimestral').count(),
        'entregas_semestrales': Entrega.objects.filter(periodicidad='semestral').count(),
        'entregas_anuales': Entrega.objects.filter(periodicidad='anual').count(),
        'entregas_publicos': Entrega.objects.filter(visibilidad='publico').count(),
        'entregas_privados': Entrega.objects.filter(visibilidad='privado').count(),
    }

    entregas_qs = entregas.select_related(
        'unidad', 'colaborador_responsable__usuario'
    ).order_by('-fecha_creacion')
    paginator = Paginator(entregas_qs, 15)
    page = paginator.get_page(request.GET.get('page', 1))

    unidades_top = UnidadOrganizativa.objects.annotate(
        num_entregas=Count('entregas')
    ).filter(num_entregas__gt=0).order_by('-num_entregas')[:5]

    solicitudes_activas = SolicitudPuntual.objects.filter(
        activa=True
    ).order_by('fecha_limite')

    meses_entregas, totales_entregas_mes = obtener_datos_graficos_meses(Entrega.objects, 'fecha_creacion')

    entregas_por_unidad = UnidadOrganizativa.objects.annotate(
        num_ent=Count('entregas')
    ).filter(num_ent__gt=0).order_by('-num_ent')[:5]

    unidades_nombres = []
    unidades_totales = []
    for u in entregas_por_unidad:
        nombre = u.nombre[:20] + '...' if len(u.nombre) > 20 else u.nombre
        unidades_nombres.append(nombre)
        unidades_totales.append(u.num_ent)

    solicitudes_por_unidad = UnidadOrganizativa.objects.annotate(
        total_solic=Count('solicitudes_puntuales', filter=Q(solicitudes_puntuales__activa=True))
    ).filter(total_solic__gt=0).order_by('-total_solic')[:5]

    unidades_solicitudes_nombres = []
    unidades_solicitudes_totales = []
    for u in solicitudes_por_unidad:
        nombre = u.nombre[:20] + '...' if len(u.nombre) > 20 else u.nombre
        unidades_solicitudes_nombres.append(nombre)
        unidades_solicitudes_totales.append(u.total_solic)

    meses_respuesta, promedios_respuesta, totales_respuesta = calcular_tiempos_respuesta()

    # ── Dashboard mejorado: actividad, tendencias ────────────────
    actividad_reciente = (
        RegistroAuditoria.objects.select_related('usuario')
        .exclude(accion__in=['login', 'logout'])
        .order_by('-fecha')[:10]
    )

    hoy = timezone.now()
    inicio_mes = hoy.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    inicio_mes_anterior = (inicio_mes - timedelta(days=1)).replace(day=1)

    entregas_este_mes = Entrega.objects.filter(fecha_creacion__gte=inicio_mes).count()
    entregas_mes_ant = Entrega.objects.filter(
        fecha_creacion__gte=inicio_mes_anterior, fecha_creacion__lt=inicio_mes
    ).count()
    tendencia_entregas = (
        round(((entregas_este_mes - entregas_mes_ant) / entregas_mes_ant) * 100)
        if entregas_mes_ant > 0
        else (100 if entregas_este_mes > 0 else 0)
    )

    solicitudes_vencidas = SolicitudPuntual.objects.filter(
        activa=True, fecha_limite__lt=date_today.today()
    ).count()

    total_docs_drive = DocumentoDrive.objects.count()

    # ── Semáforo de riesgo (SIGMA v2) ───────────────────────────
    predicciones_semaforo = []
    if request.user.is_staff or request.user.is_superuser:
        try:
            from .models import PrediccionCumplimiento
            predicciones_semaforo = (
                PrediccionCumplimiento.objects
                .select_related('unidad')
                .order_by('nivel', 'porcentaje')[:10]
            )
        except Exception:
            pass

    context = {
        **stats,
        'page': page,
        'querystring': _build_qs(request),
        'unidades_top': unidades_top,
        'solicitudes_activas': solicitudes_activas,
        'filtro_actual': {'periodo': periodo, 'visibilidad': visibilidad},
        'meses': json.dumps(meses_entregas),
        'totales_mes': json.dumps(totales_entregas_mes),
        'unidades_nombres': json.dumps(unidades_nombres),
        'unidades_totales': json.dumps(unidades_totales),
        'unidades_solicitudes_nombres': json.dumps(unidades_solicitudes_nombres),
        'unidades_solicitudes_totales': json.dumps(unidades_solicitudes_totales),
        'meses_respuesta': json.dumps(meses_respuesta),
        'promedios_respuesta': json.dumps(promedios_respuesta),
        'totales_respuesta': json.dumps(totales_respuesta),
        'actividad_reciente': actividad_reciente,
        'entregas_este_mes': entregas_este_mes,
        'tendencia_entregas': tendencia_entregas,
        'solicitudes_vencidas': solicitudes_vencidas,
        'total_docs_drive': total_docs_drive,
        'predicciones_semaforo': predicciones_semaforo,
    }

    return render(request, 'core/visor_maestro.html', context)


# ============================================================
# PANEL DE GRÁFICOS
# ============================================================

@admin_required
def panel_graficos(request):
    try:
        periodo = request.GET.get('periodo', 'mes')
        año = request.GET.get('año', str(timezone.now().year))
        fecha_inicio = request.GET.get('fecha_inicio')
        fecha_fin = request.GET.get('fecha_fin')

        entregas = Entrega.objects.all()
        solicitudes = SolicitudPuntual.objects.all()
        respuestas = RespuestaSolicitudPuntual.objects.all()

        if fecha_inicio:
            try:
                entregas = entregas.filter(fecha_creacion__date__gte=fecha_inicio)
                solicitudes = solicitudes.filter(fecha_creacion__date__gte=fecha_inicio)
                respuestas = respuestas.filter(fecha_entrega__date__gte=fecha_inicio)
            except (ValueError, TypeError):
                pass

        if fecha_fin:
            try:
                entregas = entregas.filter(fecha_creacion__date__lte=fecha_fin)
                solicitudes = solicitudes.filter(fecha_creacion__date__lte=fecha_fin)
                respuestas = respuestas.filter(fecha_entrega__date__lte=fecha_fin)
            except (ValueError, TypeError):
                pass

        años_qs = entregas.annotate(
            año_num=ExtractYear('fecha_creacion')
        ).values('año_num').annotate(
            total=Count('id')
        ).order_by('año_num')

        años_lista = [str(a['año_num']) for a in años_qs if a['año_num']]
        entregas_por_año = [a['total'] for a in años_qs if a['año_num']]

        if not años_lista:
            años_lista = [str(timezone.now().year)]
            entregas_por_año = [0]

        entregas_mes_año = entregas.filter(
            fecha_creacion__year=año
        ).annotate(
            mes=TruncMonth('fecha_creacion')
        ).values('mes').annotate(
            total=Count('id')
        ).order_by('mes')

        meses_año = [e['mes'].strftime('%b') for e in entregas_mes_año if e['mes']]
        totales_mes_año = [e['total'] for e in entregas_mes_año]

        if not meses_año:
            meses_año = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
            totales_mes_año = [0] * 12

        años_disponibles = [str(a) for a in range(2023, timezone.now().year + 1)]
        datos_apilados = {a: [] for a in años_disponibles}
        for a in años_disponibles:
            for tipo in TIPOS_PERIODICIDAD:
                count = entregas.filter(fecha_creacion__year=a, periodicidad=tipo).count()
                datos_apilados[a].append(count)

        unidades_top_radar = UnidadOrganizativa.objects.annotate(
            num_ent=Count('entregas')
        ).order_by('-num_ent')[:8]

        unidades_radar = [u.nombre[:15] + '...' if len(u.nombre) > 15 else u.nombre for u in unidades_top_radar]
        entregas_radar = [u.num_ent for u in unidades_top_radar]

        if not unidades_radar:
            unidades_radar = ['Sin datos']
            entregas_radar = [0]

        datos_dispersion = []
        for solicitud in solicitudes.filter(activa=False):
            primera_respuesta = solicitud.respuestas.order_by('fecha_entrega').first()
            if primera_respuesta:
                delta = primera_respuesta.fecha_entrega - solicitud.fecha_creacion
                dias = round(delta.total_seconds() / 86400, 1)
                datos_dispersion.append({
                    'x': dias,
                    'y': solicitud.respuestas.count(),
                    'label': solicitud.titulo[:20]
                })

        if not datos_dispersion:
            datos_dispersion = [{'x': 0, 'y': 0, 'label': 'Sin datos'}]

        entregas_por_dia = entregas.annotate(
            dia_semana=ExtractWeekDay('fecha_creacion')
        ).values('dia_semana').annotate(
            total=Count('id')
        ).order_by('dia_semana')

        dias_semana = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb']
        calor_datos = [0] * 7
        for item in entregas_por_dia:
            if item['dia_semana']:
                idx = int(item['dia_semana']) - 1
                if 0 <= idx < 7:
                    calor_datos[idx] = item['total']

        trunc_func = {
            'dia': TruncDay, 'semana': TruncWeek,
            'mes': TruncMonth, 'año': TruncYear,
        }.get(periodo, TruncMonth)

        formato_fecha = {
            'dia': '%d/%m/%Y', 'semana': 'Semana %W',
            'mes': '%b %Y', 'año': '%Y',
        }.get(periodo, '%b %Y')

        entregas_por_periodo = entregas.annotate(
            periodo=trunc_func('fecha_creacion')
        ).values('periodo').annotate(
            total=Count('id')
        ).order_by('periodo')

        periodos = []
        totales_entregas = []
        for item in entregas_por_periodo:
            if item['periodo']:
                periodos.append(item['periodo'].strftime(formato_fecha))
                totales_entregas.append(item['total'])

        solicitudes_por_periodo = solicitudes.annotate(
            periodo=trunc_func('fecha_creacion')
        ).values('periodo').annotate(
            total=Count('id')
        ).order_by('periodo')

        totales_solicitudes = [item['total'] for item in solicitudes_por_periodo if item['periodo']]

        respuestas_por_periodo = respuestas.annotate(
            periodo=trunc_func('fecha_entrega')
        ).values('periodo').annotate(
            total=Count('id')
        ).order_by('periodo')

        totales_respuestas = [item['total'] for item in respuestas_por_periodo if item['periodo']]

        tiempos_respuesta = []
        for solicitud in solicitudes.filter(activa=False):
            primera_respuesta = solicitud.respuestas.order_by('fecha_entrega').first()
            if primera_respuesta:
                delta = primera_respuesta.fecha_entrega - solicitud.fecha_creacion
                tiempos_respuesta.append(delta.total_seconds() / 86400)

        promedio_respuesta_global = sum(tiempos_respuesta) / len(tiempos_respuesta) if tiempos_respuesta else 0

        min_length = min(len(periodos), len(totales_entregas))
        periodos = periodos[:min_length]
        totales_entregas = totales_entregas[:min_length]

        while len(totales_solicitudes) < len(periodos):
            totales_solicitudes.append(0)
        while len(totales_respuestas) < len(periodos):
            totales_respuestas.append(0)

        totales_solicitudes = totales_solicitudes[:len(periodos)]
        totales_respuestas = totales_respuestas[:len(periodos)]

        unidades_top = UnidadOrganizativa.objects.annotate(
            num_ent=Count('entregas')
        ).order_by('-num_ent')[:10]

        unidades_nombres = [u.nombre[:25] + '...' if len(u.nombre) > 25 else u.nombre for u in unidades_top]
        unidades_totales = [u.num_ent for u in unidades_top]

        if not unidades_nombres:
            unidades_nombres = ['Sin datos']
            unidades_totales = [0]

        conteos_periodicidad = [Entrega.objects.filter(periodicidad=tipo).count() for tipo in TIPOS_PERIODICIDAD]
        publicos = Entrega.objects.filter(visibilidad='publico').count()
        privados = Entrega.objects.filter(visibilidad='privado').count()
        años_disponibles_list = list(range(2020, timezone.now().year + 1))

        context = {
            'periodos': json.dumps(periodos),
            'totales_entregas': json.dumps(totales_entregas),
            'totales_solicitudes': json.dumps(totales_solicitudes),
            'totales_respuestas': json.dumps(totales_respuestas),
            'unidades_nombres': json.dumps(unidades_nombres),
            'unidades_totales': json.dumps(unidades_totales),
            'tipos_periodicidad': json.dumps(TIPOS_PERIODICIDAD),
            'conteos_periodicidad': json.dumps(conteos_periodicidad),
            'publicos': publicos,
            'privados': privados,
            'promedio_respuesta_global': round(promedio_respuesta_global, 1),
            'periodo_seleccionado': periodo,
            'fecha_inicio': fecha_inicio,
            'fecha_fin': fecha_fin,
            'años': json.dumps(años_lista),
            'entregas_por_año': json.dumps(entregas_por_año),
            'año_seleccionado': año,
            'años_disponibles': años_disponibles_list,
            'meses_año': json.dumps(meses_año),
            'totales_mes_año': json.dumps(totales_mes_año),
            'datos_apilados': {a: json.dumps(v) for a, v in datos_apilados.items()},
            'unidades_radar': json.dumps(unidades_radar),
            'entregas_radar': json.dumps(entregas_radar),
            'datos_dispersion': json.dumps(datos_dispersion),
            'dias_semana': json.dumps(dias_semana),
            'calor_datos': json.dumps(calor_datos),
            'total_entregas': Entrega.objects.count(),
            'total_solicitudes': SolicitudPuntual.objects.count(),
            'total_respuestas': RespuestaSolicitudPuntual.objects.count(),
            'total_unidades': UnidadOrganizativa.objects.count(),
        }

        return render(request, 'core/panel_graficos.html', context)

    except Exception as e:
        messages.error(request, f'❌ Error al cargar los gráficos: {str(e)}')
        return render(request, 'core/panel_graficos.html', contexto_graficos_vacio())


# ============================================================
# VISTAS PARA COLABORADORES
# ============================================================

@colaborador_required
def subir_entrega(request):
    if request.method == 'POST':
        form = EntregaForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            entrega = form.save(commit=False)
            entrega.creado_por = request.user
            entrega.ultima_modificacion_por = request.user
            entrega.save()
            registrar_historial(
                entrega=entrega,
                usuario=request.user,
                accion='creacion',
                descripcion=f'Entrega creada: {entrega.nombre_informe}'
            )
            messages.success(request, f'✅ Entrega "{entrega.nombre_informe}" subida correctamente')
            return redirect('mis_entregas')
    else:
        form = EntregaForm(user=request.user)

    return render(request, 'core/subir_entrega.html', {'form': form, 'titulo': 'Subir nueva entrega'})


@colaborador_required
def mis_entregas(request):
    if request.user.is_superuser:
        entregas = Entrega.objects.all().order_by('-fecha_creacion')
        unidad = None
        mensaje_super_admin = "👑 Viendo TODAS las entregas como Super Admin"
    else:
        if not hasattr(request.user, 'colaborador'):
            messages.error(request, '❌ No tienes un colaborador asociado')
            return redirect('visor_maestro')
        unidad = request.user.colaborador.unidad
        entregas = Entrega.objects.filter(unidad=unidad).order_by('-fecha_creacion')
        mensaje_super_admin = None

    paginator = Paginator(entregas, 20)
    page = paginator.get_page(request.GET.get('page', 1))

    context = {
        'page': page,
        'unidad': unidad,
        'total_entregas': entregas.count(),
        'publicos': entregas.filter(visibilidad='publico').count(),
        'privados': entregas.filter(visibilidad='privado').count(),
        'mensaje_super_admin': mensaje_super_admin,
    }
    return render(request, 'core/mis_entregas.html', context)


@login_required
def editar_entrega(request, pk):
    entrega = get_object_or_404(Entrega, pk=pk)

    if not (request.user.is_superuser or
            request.user.is_staff or
            (hasattr(request.user, 'colaborador') and
             entrega.colaborador_responsable == request.user.colaborador)):
        messages.error(request, '❌ No tienes permiso para editar esta entrega')
        return redirect('visor_maestro')

    if request.method == 'POST':
        form = EntregaForm(request.POST, request.FILES, instance=entrega, user=request.user)
        if form.is_valid():
            entrega_antes = Entrega.objects.get(pk=pk)
            entrega = form.save()
            comparar_cambios(entrega_antes, entrega, request.user)
            messages.success(request, f'✅ Entrega "{entrega.nombre_informe}" actualizada')
            return redirect('visor_maestro' if request.user.is_staff else 'mis_entregas')
    else:
        form = EntregaForm(instance=entrega, user=request.user)

    return render(request, 'core/subir_entrega.html', {'form': form, 'titulo': f'Editar: {entrega.nombre_informe}'})


# ============================================================
# VISTAS DE ADMINISTRACIÓN
# ============================================================

@super_admin_required
def panel_administracion(request):
    return redirect('admin_dashboard')


# ============================================================
# VISTAS DE UNIDADES
# ============================================================

@misma_unidad_required
def detalle_unidad(request, unidad_id):
    unidad = get_object_or_404(UnidadOrganizativa, id=unidad_id)
    entregas = Entrega.objects.filter(unidad=unidad).order_by('-fecha_creacion')
    context = {
        'unidad': unidad,
        'entregas': entregas,
        'total_entregas': entregas.count(),
        'colaboradores': Colaborador.objects.filter(unidad=unidad, activo=True),
    }
    return render(request, 'core/detalle_unidad.html', context)


# ============================================================
# VISTAS PÚBLICAS
# ============================================================

def entregas_publicas(request):
    entregas = Entrega.objects.filter(
        visibilidad='publico'
    ).select_related('unidad').order_by('-fecha_creacion')
    paginator = Paginator(entregas, 20)
    page = paginator.get_page(request.GET.get('page', 1))
    return render(request, 'core/entregas_publicas.html', {'page': page})


# ============================================================
# VISTAS PARA ARCHIVOS
# ============================================================

@login_required
def ver_archivo(request, entrega_id):
    entrega = get_object_or_404(Entrega, id=entrega_id)

    if not (request.user.is_superuser or
            request.user.is_staff or
            (hasattr(request.user, 'colaborador') and
             request.user.colaborador.unidad == entrega.unidad) or
            entrega.visibilidad == 'publico'):
        messages.error(request, '⛔ No tienes permiso para ver este archivo')
        return redirect('visor_maestro')

    if not entrega.archivo_adjunto:
        messages.error(request, '❌ Esta entrega no tiene archivo adjunto')
        return redirect('visor_maestro')

    try:
        return FileResponse(open(entrega.archivo_adjunto.path, 'rb'), as_attachment=False)
    except FileNotFoundError:
        messages.error(request, '❌ El archivo no existe en el servidor')
        return redirect('visor_maestro')


@login_required
def descargar_archivo(request, entrega_id):
    entrega = get_object_or_404(Entrega, id=entrega_id)

    if not (request.user.is_superuser or
            request.user.is_staff or
            (hasattr(request.user, 'colaborador') and
             request.user.colaborador.unidad == entrega.unidad) or
            entrega.visibilidad == 'publico'):
        messages.error(request, '⛔ No tienes permiso para descargar este archivo')
        return redirect('visor_maestro')

    if not entrega.archivo_adjunto:
        messages.error(request, '❌ Esta entrega no tiene archivo adjunto')
        return redirect('visor_maestro')

    try:
        return FileResponse(
            open(entrega.archivo_adjunto.path, 'rb'),
            as_attachment=True,
            filename=entrega.nombre_archivo_original or os.path.basename(entrega.archivo_adjunto.name)
        )
    except FileNotFoundError:
        messages.error(request, '❌ El archivo no existe en el servidor')
        return redirect('visor_maestro')


# ============================================================
# EXPORTACIÓN
# ============================================================

@admin_required
def exportar_entregas_excel(request):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Entregas SIGMA"

    headers = ['ID', 'Nombre', 'Unidad', 'Período Inicio', 'Período Fin',
               'Periodicidad', 'Visibilidad', 'Fecha Creación', 'Archivo']
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="303845", end_color="303845", fill_type="solid")

    for col_num, _ in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    for e in Entrega.objects.select_related('unidad').order_by('-fecha_creacion'):
        ws.append([
            e.id, e.nombre_informe, e.unidad.nombre,
            e.fecha_inicio.strftime('%d/%m/%Y'),
            e.fecha_fin.strftime('%d/%m/%Y'),
            e.get_periodicidad_display(),
            e.get_visibilidad_display(),
            e.fecha_creacion.strftime('%d/%m/%Y %H:%M'),
            'Sí' if e.archivo_adjunto else 'No'
        ])

    for col in ws.columns:
        max_length = max((len(str(cell.value)) for cell in col if cell.value), default=0)
        ws.column_dimensions[col[0].column_letter].width = min(max_length + 2, 50)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=entregas_sigma.xlsx'
    wb.save(response)
    return response


@admin_required
def exportar_entregas_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename=entregas_sigma.pdf'

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter))
    elements = []

    data = [['ID', 'Nombre', 'Unidad', 'Período', 'Periodicidad', 'Visibilidad']]
    for e in Entrega.objects.select_related('unidad').order_by('-fecha_creacion')[:50]:
        data.append([
            str(e.id),
            e.nombre_informe[:40] + '...' if len(e.nombre_informe) > 40 else e.nombre_informe,
            e.unidad.nombre[:20] + '...' if len(e.unidad.nombre) > 20 else e.unidad.nombre,
            f"{e.fecha_inicio.strftime('%d/%m/%Y')} - {e.fecha_fin.strftime('%d/%m/%Y')}",
            e.get_periodicidad_display(),
            e.get_visibilidad_display()
        ])

    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#303845')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))

    elements.append(table)
    doc.build(elements)
    response.write(buffer.getvalue())
    buffer.close()
    return response


# ============================================================
# INFO DE ARCHIVOS (JSON)
# ============================================================

@login_required
def obtener_info_archivo(request, entrega_id):
    entrega = get_object_or_404(Entrega, id=entrega_id)

    if not entrega.archivo_adjunto:
        return JsonResponse({'error': 'No tiene archivo'}, status=404)

    nombre = entrega.nombre_archivo_original or os.path.basename(entrega.archivo_adjunto.name)
    extension = os.path.splitext(nombre)[1].lower()
    tamano = entrega.tamano_archivo or 0
    es_imagen = extension in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.svg']

    data = {
        'id': entrega.id,
        'nombre': nombre,
        'icono': obtener_icono_archivo(nombre),
        'color': obtener_color_archivo(nombre),
        'tamano': formatear_tamano(tamano),
        'tamano_bytes': tamano,
        'extension': extension,
        'es_imagen': es_imagen,
        'url_archivo': entrega.archivo_adjunto.url,
        'url_descarga': f"/descargar-archivo/{entrega.id}/",
        'url_ver': f"/ver-archivo/{entrega.id}/",
    }

    if es_imagen and tamano > 0:
        try:
            with Image.open(entrega.archivo_adjunto.path) as img:
                data['ancho'] = img.width
                data['alto'] = img.height
        except Exception:
            pass

    return JsonResponse(data)


# ============================================================
# BANDEJA DE SOLICITUDES
# ============================================================

@colaborador_required
def bandeja_solicitudes(request):
    hoy = date_today.today()
    unidad = None
    mensaje_super_admin = None

    if request.user.is_superuser:
        pend_qs = SolicitudPuntual.objects.filter(activa=True).order_by('fecha_limite')
        resp_qs = RespuestaSolicitudPuntual.objects.all().select_related(
            'solicitud', 'unidad', 'colaborador_responsable__usuario'
        ).order_by('-fecha_entrega')
        mensaje_super_admin = "👑 Viendo TODAS las solicitudes como Super Admin"
    else:
        if not hasattr(request.user, 'colaborador'):
            messages.error(request, '❌ No tienes un colaborador asociado')
            return redirect('visor_maestro')
        unidad = request.user.colaborador.unidad
        pend_qs = SolicitudPuntual.objects.filter(activa=True).filter(
            Q(dirigido_a_todas=True) | Q(unidades_especificas=unidad)
        ).exclude(respuestas__unidad=unidad).distinct().order_by('fecha_limite')
        resp_qs = RespuestaSolicitudPuntual.objects.filter(
            unidad=unidad
        ).select_related('solicitud').order_by('-fecha_entrega')

    total_pendientes = pend_qs.count()

    pag_p = Paginator(pend_qs, 15)
    page_p = pag_p.get_page(request.GET.get('page_p', 1))
    calcular_dias_restantes(page_p.object_list)

    pag_r = Paginator(resp_qs, 15)
    page_r = pag_r.get_page(request.GET.get('page_r', 1))

    context = {
        'page_p': page_p,
        'page_r': page_r,
        'unidad': unidad,
        'total_pendientes': total_pendientes,
        'hoy': hoy,
        'mensaje_super_admin': mensaje_super_admin,
        'querystring': _build_qs(request),
    }
    return render(request, 'core/bandeja_solicitudes.html', context)


@colaborador_required
def responder_solicitud(request, solicitud_id):
    solicitud = get_object_or_404(SolicitudPuntual, id=solicitud_id, activa=True)

    if request.user.is_superuser:
        if request.method == 'POST':
            unidad_id = request.POST.get('unidad_id')
            if not unidad_id:
                messages.error(request, '❌ Debes seleccionar una unidad')
            else:
                unidad = get_object_or_404(UnidadOrganizativa, id=unidad_id)
                nombre_informe = request.POST.get('nombre_informe')
                observaciones = request.POST.get('observaciones')
                archivo = request.FILES.get('archivo')
                if not nombre_informe:
                    messages.error(request, '❌ Debes indicar el nombre del informe')
                else:
                    RespuestaSolicitudPuntual.objects.create(
                        solicitud=solicitud, unidad=unidad,
                        colaborador_responsable=None,
                        nombre_informe=nombre_informe,
                        observaciones=observaciones,
                        archivo_adjunto=archivo
                    )
                    messages.success(request, f'✅ Respuesta enviada para "{solicitud.titulo}"')
                    return redirect('bandeja_solicitudes')

        context = {
            'solicitud': solicitud,
            'unidades': UnidadOrganizativa.objects.filter(activo=True),
            'es_super_admin': True,
        }
        return render(request, 'core/responder_solicitud.html', context)

    if not hasattr(request.user, 'colaborador'):
        messages.error(request, '❌ No tienes un colaborador asociado')
        return redirect('visor_maestro')

    unidad = request.user.colaborador.unidad

    if not (solicitud.dirigido_a_todas or unidad in solicitud.unidades_especificas.all()):
        messages.error(request, '⛔ No tienes que responder esta solicitud')
        return redirect('bandeja_solicitudes')

    if RespuestaSolicitudPuntual.objects.filter(solicitud=solicitud, unidad=unidad).exists():
        messages.error(request, '❌ Ya has respondido a esta solicitud')
        return redirect('bandeja_solicitudes')

    if request.method == 'POST':
        nombre_informe = request.POST.get('nombre_informe')
        observaciones = request.POST.get('observaciones')
        archivo = request.FILES.get('archivo')
        if not nombre_informe:
            messages.error(request, '❌ Debes indicar el nombre del informe')
        else:
            RespuestaSolicitudPuntual.objects.create(
                solicitud=solicitud, unidad=unidad,
                colaborador_responsable=request.user.colaborador,
                nombre_informe=nombre_informe,
                observaciones=observaciones,
                archivo_adjunto=archivo
            )
            messages.success(request, f'✅ Respuesta enviada para "{solicitud.titulo}"')
            return redirect('bandeja_solicitudes')

    return render(request, 'core/responder_solicitud.html', {'solicitud': solicitud, 'unidad': unidad})


@login_required
def detalle_solicitud(request, solicitud_id):
    solicitud = get_object_or_404(SolicitudPuntual, id=solicitud_id)
    respuestas = solicitud.respuestas.select_related('unidad', 'colaborador_responsable__usuario')
    return render(request, 'core/detalle_solicitud.html', {'solicitud': solicitud, 'respuestas': respuestas})


# ============================================================
# HISTORIAL DE ENTREGAS
# ============================================================

@login_required
def historial_entrega(request, entrega_id):
    entrega = get_object_or_404(Entrega, id=entrega_id)

    if not (request.user.is_superuser or
            request.user.is_staff or
            (hasattr(request.user, 'colaborador') and
             request.user.colaborador.unidad == entrega.unidad)):
        messages.error(request, '⛔ No tienes permiso para ver el historial')
        return redirect('visor_maestro')

    historial = entrega.historial.select_related('usuario').all()
    return render(request, 'core/historial_entrega.html', {'entrega': entrega, 'historial': historial})


# ============================================================
# VERIFICACIÓN DE DOCUMENTOS (SIGMA v2 — QR firma digital)
# ============================================================

def verificar_documento(request, token: str):
    """
    Vista pública (sin login) para verificar la autenticidad de un documento
    escaneando su código QR.

    URL: /verificar-documento/<token>/
    """
    from .utils_archivos import verificar_token_documento

    entrega = None
    valido = False
    error = ''

    try:
        # El token tiene formato: <timestamp_hex>_<hmac>
        # El entrega_id se pasa como query param ?id=XX
        entrega_id = request.GET.get('id')
        if not entrega_id:
            error = 'Parámetro faltante.'
        else:
            entrega_id = int(entrega_id)
            entrega = get_object_or_404(Entrega, pk=entrega_id)
            if entrega.verificacion_token and entrega.archivo_hash:
                valido = verificar_token_documento(token, entrega_id, entrega.archivo_hash)
                if not valido:
                    error = 'La firma del documento no coincide. El documento puede haber sido alterado.'
            else:
                error = 'Este documento no tiene firma digital registrada.'
    except (ValueError, TypeError):
        error = 'Token inválido.'

    return render(request, 'core/verificar_documento.html', {
        'entrega': entrega,
        'valido': valido,
        'error': error,
        'token': token,
    })
