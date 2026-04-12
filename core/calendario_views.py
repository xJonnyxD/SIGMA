"""
SIGMA — Calendario inteligente.

Vista mensual que combina:
  - Eventos manuales (EventoCalendario)
  - Solicitudes Puntuales (fecha_limite)
  - Plantillas de Vaciado (fecha_limite)
  - Entregas (fecha_fin)

Los eventos manuales se cargan también vía API JSON (evento_views.py).
"""

import calendar
from datetime import date

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render

from .models import (
    Entrega, EventoCalendario, PlantillaVaciado, SolicitudPuntual, UnidadOrganizativa,
)


NOMBRES_MES = [
    '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
]


@login_required
def calendario_vencimientos(request):
    hoy = date.today()
    try:
        anio = int(request.GET.get('anio', hoy.year))
        mes  = int(request.GET.get('mes',  hoy.month))
        if mes < 1:  mes, anio = 12, anio - 1
        if mes > 12: mes, anio = 1,  anio + 1
    except (ValueError, TypeError):
        anio, mes = hoy.year, hoy.month

    _, ultimo_num = calendar.monthrange(anio, mes)
    ultimo_dia    = date(anio, mes, ultimo_num)

    es_admin = request.user.is_staff or request.user.is_superuser

    # ── Recopilar vencimientos automáticos ─────────────────────────
    eventos_por_dia = {}

    def agregar(dia, tipo, titulo, url='#', color='#4A5568', pk=None):
        if 1 <= dia <= ultimo_num:
            eventos_por_dia.setdefault(dia, []).append({
                'tipo': tipo, 'titulo': titulo,
                'url': url, 'color': color, 'pk': pk,
                'manual': False,
            })

    # Solicitudes puntuales
    for s in SolicitudPuntual.objects.filter(
        activa=True, fecha_limite__year=anio, fecha_limite__month=mes,
    ):
        agregar(s.fecha_limite.day, 'Solicitud', s.titulo, '#', '#f59e0b', s.pk)

    # Vaciados
    for v in PlantillaVaciado.objects.filter(
        activo=True, fecha_limite__year=anio, fecha_limite__month=mes,
    ):
        if v.fecha_limite:
            agregar(v.fecha_limite.day, 'Vaciado', v.titulo, '#', '#8b5cf6', v.pk)

    # Entregas
    ent_qs = Entrega.objects.filter(fecha_fin__year=anio, fecha_fin__month=mes)
    if not es_admin and hasattr(request.user, 'colaborador'):
        unidad = getattr(request.user.colaborador, 'unidad', None)
        if unidad:
            ent_qs = ent_qs.filter(unidad=unidad)
    for e in ent_qs:
        if e.fecha_fin:
            agregar(e.fecha_fin.day, 'Entrega', e.nombre_informe, '#', '#3b82f6', e.pk)

    # ── Eventos manuales del mes ────────────────────────────────────
    eventos_qs = EventoCalendario.objects.filter(
        fecha_inicio__lte=ultimo_dia,
        fecha_fin__gte=date(anio, mes, 1),
    ).select_related('creado_por', 'unidad')

    if not es_admin:
        eventos_qs = eventos_qs.filter(
            Q(es_privado=False) | Q(creado_por=request.user)
        )

    for ev in eventos_qs:
        # El evento puede durar varios días; lo añadimos a cada día del mes
        d = max(ev.fecha_inicio, date(anio, mes, 1))
        fin = min(ev.fecha_fin or ev.fecha_inicio, ultimo_dia)
        while d <= fin:
            if d.month == mes and d.year == anio:
                eventos_por_dia.setdefault(d.day, []).append({
                    'tipo':   ev.get_tipo_display().replace('📅 ', '').replace('✅ ', '')
                              .replace('⏰ ', '').replace('🔔 ', '').replace('🎉 ', '')
                              .replace('📚 ', '').replace('📌 ', ''),
                    'titulo': ev.titulo,
                    'url':    '#',
                    'color':  ev.color,
                    'pk':     ev.pk,
                    'manual': True,
                    'hora':   ev.hora_inicio.strftime('%H:%M') if ev.hora_inicio else '',
                    'es_privado': ev.es_privado,
                })
            from datetime import timedelta
            d += timedelta(days=1)

    # ── Próximos eventos (sidebar) ──────────────────────────────────
    proximos_qs = EventoCalendario.objects.filter(
        fecha_inicio__gte=hoy,
    ).order_by('fecha_inicio', 'hora_inicio')

    if not es_admin:
        proximos_qs = proximos_qs.filter(
            Q(es_privado=False) | Q(creado_por=request.user)
        )
    proximos = list(proximos_qs[:8])

    # ── Estadísticas del mes ────────────────────────────────────────
    total_eventos_mes = sum(len(v) for v in eventos_por_dia.values())

    # ── Navegación ─────────────────────────────────────────────────
    mes_ant, anio_ant = (12, anio - 1) if mes == 1  else (mes - 1, anio)
    mes_sig, anio_sig = (1,  anio + 1) if mes == 12 else (mes + 1, anio)

    # ── Unidades para el selector del modal ────────────────────────
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre') if es_admin else []

    return render(request, 'core/calendario/calendario.html', {
        'cal':              calendar.monthcalendar(anio, mes),
        'mes':              mes,
        'anio':             anio,
        'hoy':              hoy,
        'nombre_mes':       NOMBRES_MES[mes],
        'eventos_por_dia':  eventos_por_dia,
        'eventos_lista':    sorted(eventos_por_dia.items()),
        'proximos':         proximos,
        'total_eventos_mes': total_eventos_mes,
        'mes_ant': mes_ant, 'anio_ant': anio_ant,
        'mes_sig': mes_sig, 'anio_sig': anio_sig,
        'es_admin':         es_admin,
        'unidades':         unidades,
    })
