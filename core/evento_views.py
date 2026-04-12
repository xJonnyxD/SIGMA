"""
SIGMA — Vistas de Eventos del Calendario.

CRUD completo + API JSON para uso con fetch() desde el frontend.
"""

import json
from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST, require_http_methods

from .models import EventoCalendario, UnidadOrganizativa
from .utils_auditoria import log_auditoria


def _evento_a_dict(evento):
    """Serializa un EventoCalendario a dict JSON-safe."""
    return {
        'id':           evento.pk,
        'titulo':       evento.titulo,
        'descripcion':  evento.descripcion,
        'notas':        evento.notas,
        'lugar':        evento.lugar,
        'tipo':         evento.tipo,
        'tipo_label':   evento.get_tipo_display(),
        'color':        evento.color,
        'fecha_inicio': evento.fecha_inicio.isoformat(),
        'fecha_fin':    evento.fecha_fin.isoformat() if evento.fecha_fin else None,
        'hora_inicio':  evento.hora_inicio.strftime('%H:%M') if evento.hora_inicio else '',
        'hora_fin':     evento.hora_fin.strftime('%H:%M') if evento.hora_fin else '',
        'es_privado':   evento.es_privado,
        'es_multidia':  evento.es_multidia,
        'unidad_id':    evento.unidad_id,
        'unidad_nombre': evento.unidad.nombre if evento.unidad else '',
        'creado_por':   evento.creado_por.get_full_name() or evento.creado_por.username,
        'recordatorio_dias': evento.recordatorio_dias,
        'editable':     True,  # el frontend recibe solo eventos que el user puede editar
    }


def _puede_ver(user, evento):
    """¿Puede este usuario ver el evento?"""
    if not evento.es_privado:
        return True
    if evento.creado_por == user:
        return True
    if user.is_staff or user.is_superuser:
        return True
    return False


def _puede_editar(user, evento):
    """¿Puede este usuario editar/eliminar el evento?"""
    if user.is_superuser:
        return True
    return evento.creado_por == user


# ─── API: Listar eventos de un rango ────────────────────────────────────────

@login_required
def api_eventos(request):
    """
    GET /eventos/api/?mes=3&anio=2026
    Devuelve JSON con todos los eventos del mes visibles para el usuario.
    """
    try:
        mes  = int(request.GET.get('mes', date.today().month))
        anio = int(request.GET.get('anio', date.today().year))
    except ValueError:
        return JsonResponse({'error': 'Parámetros inválidos'}, status=400)

    from calendar import monthrange
    _, ultimo_dia = monthrange(anio, mes)
    inicio = date(anio, mes, 1)
    fin    = date(anio, mes, ultimo_dia)

    qs = EventoCalendario.objects.filter(
        fecha_inicio__lte=fin,
        fecha_fin__gte=inicio,
    ).select_related('creado_por', 'unidad')

    # Filtrar privados
    if not (request.user.is_staff or request.user.is_superuser):
        from django.db.models import Q
        qs = qs.filter(
            Q(es_privado=False) |
            Q(creado_por=request.user)
        )

    eventos = []
    for e in qs:
        if _puede_ver(request.user, e):
            d = _evento_a_dict(e)
            d['editable'] = _puede_editar(request.user, e)
            eventos.append(d)

    return JsonResponse({'eventos': eventos})


# ─── API: Crear evento ───────────────────────────────────────────────────────

@login_required
@require_POST
def api_crear_evento(request):
    """POST /eventos/crear/ — crea un evento y devuelve JSON."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)

    titulo = data.get('titulo', '').strip()
    if not titulo:
        return JsonResponse({'error': 'El título es obligatorio'}, status=400)

    try:
        fecha_inicio = date.fromisoformat(data['fecha_inicio'])
    except (KeyError, ValueError):
        return JsonResponse({'error': 'Fecha de inicio inválida'}, status=400)

    fecha_fin_raw = data.get('fecha_fin', '')
    try:
        fecha_fin = date.fromisoformat(fecha_fin_raw) if fecha_fin_raw else fecha_inicio
    except ValueError:
        fecha_fin = fecha_inicio

    tipo  = data.get('tipo', 'reunion')
    color = EventoCalendario.COLORES_TIPO.get(tipo, '#6b7280')
    # Permitir color personalizado si se envía
    if data.get('color') and data['color'].startswith('#'):
        color = data['color']

    hora_inicio_raw = data.get('hora_inicio', '')
    hora_fin_raw    = data.get('hora_fin', '')

    from datetime import time as dtime
    def parse_time(s):
        try:
            parts = s.split(':')
            return dtime(int(parts[0]), int(parts[1]))
        except Exception:
            return None

    unidad = None
    unidad_id = data.get('unidad_id')
    if unidad_id:
        unidad = UnidadOrganizativa.objects.filter(pk=unidad_id).first()

    evento = EventoCalendario.objects.create(
        titulo       = titulo,
        descripcion  = data.get('descripcion', '').strip(),
        notas        = data.get('notas', '').strip(),
        lugar        = data.get('lugar', '').strip(),
        tipo         = tipo,
        color        = color,
        fecha_inicio = fecha_inicio,
        fecha_fin    = fecha_fin,
        hora_inicio  = parse_time(hora_inicio_raw),
        hora_fin     = parse_time(hora_fin_raw),
        es_privado   = bool(data.get('es_privado', False)),
        unidad       = unidad,
        creado_por   = request.user,
        recordatorio_dias = int(data.get('recordatorio_dias', 0)),
    )

    log_auditoria(request, 'crear', 'sistema',
                  f'Evento creado: "{evento.titulo}" ({evento.fecha_inicio})')

    return JsonResponse({'success': True, 'evento': _evento_a_dict(evento)}, status=201)


# ─── API: Editar evento ──────────────────────────────────────────────────────

@login_required
@require_http_methods(['PUT', 'PATCH'])
def api_editar_evento(request, pk):
    """PUT /eventos/<pk>/editar/ — actualiza un evento."""
    evento = get_object_or_404(EventoCalendario, pk=pk)

    if not _puede_editar(request.user, evento):
        return JsonResponse({'error': 'Sin permiso para editar este evento'}, status=403)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)

    from datetime import time as dtime
    def parse_time(s):
        try:
            parts = s.split(':')
            return dtime(int(parts[0]), int(parts[1]))
        except Exception:
            return None

    if 'titulo' in data:
        titulo = data['titulo'].strip()
        if not titulo:
            return JsonResponse({'error': 'El título no puede estar vacío'}, status=400)
        evento.titulo = titulo

    if 'descripcion' in data:
        evento.descripcion = data['descripcion'].strip()
    if 'notas' in data:
        evento.notas = data['notas'].strip()
    if 'lugar' in data:
        evento.lugar = data['lugar'].strip()

    if 'tipo' in data:
        evento.tipo  = data['tipo']
        evento.color = EventoCalendario.COLORES_TIPO.get(evento.tipo, '#6b7280')
    if 'color' in data and data['color'].startswith('#'):
        evento.color = data['color']

    if 'fecha_inicio' in data:
        try:
            evento.fecha_inicio = date.fromisoformat(data['fecha_inicio'])
        except ValueError:
            pass
    if 'fecha_fin' in data:
        try:
            evento.fecha_fin = date.fromisoformat(data['fecha_fin']) if data['fecha_fin'] else evento.fecha_inicio
        except ValueError:
            pass

    if 'hora_inicio' in data:
        evento.hora_inicio = parse_time(data['hora_inicio'])
    if 'hora_fin' in data:
        evento.hora_fin = parse_time(data['hora_fin'])

    if 'es_privado' in data:
        evento.es_privado = bool(data['es_privado'])
    if 'recordatorio_dias' in data:
        evento.recordatorio_dias = int(data.get('recordatorio_dias', 0))

    if 'unidad_id' in data:
        evento.unidad = UnidadOrganizativa.objects.filter(pk=data['unidad_id']).first() if data['unidad_id'] else None

    evento.save()
    log_auditoria(request, 'editar', 'sistema',
                  f'Evento editado: "{evento.titulo}" ({evento.fecha_inicio})')

    return JsonResponse({'success': True, 'evento': _evento_a_dict(evento)})


# ─── API: Eliminar evento ────────────────────────────────────────────────────

@login_required
@require_POST
def api_eliminar_evento(request, pk):
    """POST /eventos/<pk>/eliminar/ — elimina un evento."""
    evento = get_object_or_404(EventoCalendario, pk=pk)

    if not _puede_editar(request.user, evento):
        return JsonResponse({'error': 'Sin permiso para eliminar este evento'}, status=403)

    titulo = evento.titulo
    evento.delete()
    log_auditoria(request, 'eliminar', 'sistema', f'Evento eliminado: "{titulo}"')

    return JsonResponse({'success': True})


# ─── API: Detalle de evento ──────────────────────────────────────────────────

@login_required
def api_detalle_evento(request, pk):
    """GET /eventos/<pk>/ — devuelve JSON con detalles del evento."""
    evento = get_object_or_404(EventoCalendario, pk=pk)

    if not _puede_ver(request.user, evento):
        return JsonResponse({'error': 'Sin permiso'}, status=403)

    d = _evento_a_dict(evento)
    d['editable'] = _puede_editar(request.user, evento)
    return JsonResponse(d)
