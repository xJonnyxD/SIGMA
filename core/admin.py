from django.contrib import admin
from django.utils.html import format_html
from django.utils.timesince import timesince
from django.utils import timezone
from .models import (
    UnidadOrganizativa,
    Colaborador,
    Entrega,
    HistorialEntrega,
    SolicitudPuntual,
    RespuestaSolicitudPuntual,
)


# ============================================================
# ADMIN PARA UNIDAD ORGANIZATIVA
# ============================================================

@admin.register(UnidadOrganizativa)
class UnidadOrganizativaAdmin(admin.ModelAdmin):
    list_display = [
        'nombre',
        'tipo_badge',
        'nivel',
        'activo_badge',
    ]
    
    list_filter = [
        'tipo',
        'nivel',
        'activo',
    ]
    
    search_fields = ['nombre', 'descripcion']
    
    readonly_fields = ['nivel', 'fecha_creacion', 'fecha_actualizacion']
    
    fieldsets = (
        ('Información General', {
            'fields': ('nombre', 'tipo', 'descripcion'),
        }),
        ('Jerarquía', {
            'fields': ('padre', 'nivel'),
        }),
        ('Estado', {
            'fields': ('activo',),
        }),
        ('Timestamps', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    def tipo_badge(self, obj):
        colores = {
            'concejo': '#1976d2',
            'alcalde': '#c62828',
            'direccion': '#f57c00',
            'gerencia': '#388e3c',
        }
        color = colores.get(obj.tipo, '#999')
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{}</span>',
            color,
            obj.get_tipo_display()
        )
    tipo_badge.short_description = 'Tipo'
    
    def activo_badge(self, obj):
        color = '#28a745' if obj.activo else '#dc3545'
        texto = '✅ Activa' if obj.activo else '❌ Inactiva'
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{}</span>',
            color,
            texto
        )
    activo_badge.short_description = 'Estado'


# ============================================================
# ADMIN PARA COLABORADOR
# ============================================================

@admin.register(Colaborador)
class ColaboradorAdmin(admin.ModelAdmin):
    list_display = [
        'usuario_nombre',
        'cargo',
        'unidad',
        'activo_badge',
    ]
    
    list_filter = [
        'unidad',
        'activo',
    ]
    
    search_fields = [
        'usuario__first_name',
        'usuario__last_name',
        'cargo',
    ]
    
    readonly_fields = ['fecha_creacion', 'fecha_actualizacion']
    
    fieldsets = (
        ('Usuario', {
            'fields': ('usuario',),
        }),
        ('Información Personal', {
            'fields': ('unidad', 'cargo', 'telefono_personal', 'telefono_oficina'),
        }),
        ('Datos Laborales', {
            'fields': ('proyectos', 'presupuesto_asignado', 'funciones'),
        }),
        ('Estado', {
            'fields': ('activo',),
        }),
        ('Timestamps', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    def usuario_nombre(self, obj):
        return obj.usuario.get_full_name() or obj.usuario.username
    usuario_nombre.short_description = 'Usuario'
    
    def activo_badge(self, obj):
        color = '#28a745' if obj.activo else '#dc3545'
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 8px;">{'
            '}</span>',
            color,
            '✅' if obj.activo else '❌'
        )
    activo_badge.short_description = 'Estado'



# ============================================================
# ADMIN PARA HISTORIAL ENTREGA (INLINE)
# ============================================================

class HistorialEntregaInline(admin.TabularInline):
    model = HistorialEntrega
    extra = 0
    readonly_fields = [
        'usuario',
        'accion',
        'descripcion',
        'fecha_creacion',
    ]
    can_delete = False
    
    def has_add_permission(self, request, obj=None):
        return False


# ============================================================
# ADMIN PARA ENTREGA
# ============================================================

@admin.register(Entrega)
class EntregaAdmin(admin.ModelAdmin):
    list_display = [
        'nombre_informe',
        'unidad',
        'periodicidad_badge',
        'visibilidad_badge',
        'tiene_archivo',
    ]
    
    list_filter = [
        'periodicidad',
        'visibilidad',
        'unidad',
    ]
    
    search_fields = [
        'nombre_informe',
        'unidad__nombre',
    ]
    
    readonly_fields = [
        'fecha_creacion',
        'fecha_actualizacion',
        'creado_por',
        'ultima_modificacion_por',
        'nombre_archivo_original',
        'tamano_archivo',
        'tipo_archivo',
    ]
    
    fieldsets = (
        ('Información General', {
            'fields': ('nombre_informe', 'descripcion', 'unidad', 'colaborador_responsable'),
        }),
        ('Período', {
            'fields': ('fecha_inicio', 'fecha_fin', 'periodicidad'),
        }),
        ('Archivo', {
            'fields': ('archivo_adjunto', 'nombre_archivo_original', 'tamano_archivo', 'tipo_archivo'),
        }),
        ('Configuración', {
            'fields': ('visibilidad', 'observaciones'),
        }),
        ('Auditoría', {
            'fields': ('creado_por', 'ultima_modificacion_por', 'fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    inlines = [HistorialEntregaInline]
    
    def periodicidad_badge(self, obj):
        colores = {
            'mensual': '#1976d2',
            'trimestral': '#f57c00',
            'semestral': '#388e3c',
            'anual': '#7b1fa2',
        }
        color = colores.get(obj.periodicidad, '#999')
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{}</span>',
            color,
            obj.get_periodicidad_display()
        )
    periodicidad_badge.short_description = 'Periodicidad'
    
    def visibilidad_badge(self, obj):
        color = '#28a745' if obj.es_publica() else '#999'
        icono = '🌍' if obj.es_publica() else '🔒'
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{} {}</span>',
            color,
            icono,
            obj.get_visibilidad_display()
        )
    visibilidad_badge.short_description = 'Visibilidad'
    
    def tiene_archivo(self, obj):
        if obj.archivo_adjunto:
            return format_html('<span style="color: #28a745;">✅</span>')
        return format_html('<span style="color: #dc3545;">❌</span>')
    tiene_archivo.short_description = 'Archivo'


# ============================================================
# ADMIN PARA HISTORIAL ENTREGA
# ============================================================

@admin.register(HistorialEntrega)
class HistorialEntregaAdmin(admin.ModelAdmin):
    list_display = [
        'entrega_nombre',
        'accion_badge',
        'usuario_nombre',
        'fecha_creacion',
    ]
    
    list_filter = [
        'accion',
        'fecha_creacion',
    ]
    
    search_fields = [
        'entrega__nombre_informe',
        'usuario__username',
    ]
    
    readonly_fields = [
        'entrega',
        'usuario',
        'accion',
        'descripcion',
        'campos_modificados',
        'fecha_creacion',
    ]
    
    fieldsets = (
        ('Información', {
            'fields': ('entrega', 'usuario', 'accion', 'descripcion'),
        }),
        ('Cambios', {
            'fields': ('campos_modificados',),
        }),
        ('Timestamp', {
            'fields': ('fecha_creacion',),
        }),
    )
    
    def entrega_nombre(self, obj):
        return obj.entrega.nombre_informe
    entrega_nombre.short_description = 'Entrega'
    
    def accion_badge(self, obj):
        colores = {
            'creacion': '#2e7d32',
            'edicion': '#f57c00',
            'archivo': '#1976d2',
            'visibilidad': '#7b1fa2',
            'eliminacion': '#c62828',
        }
        color = colores.get(obj.accion, '#999')
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{}</span>',
            color,
            obj.get_accion_display()
        )
    accion_badge.short_description = 'Acción'
    
    def usuario_nombre(self, obj):
        if obj.usuario:
            return obj.usuario.get_full_name() or obj.usuario.username
        return "—"
    usuario_nombre.short_description = 'Usuario'
    
    def has_add_permission(self, request):
        return False
    
    def has_delete_permission(self, request, obj=None):
        return False


# ============================================================
# ADMIN PARA SOLICITUD PUNTUAL
# ============================================================

class RespuestaSolicitudInline(admin.TabularInline):
    model = RespuestaSolicitudPuntual
    extra = 0
    readonly_fields = ['unidad', 'nombre_informe', 'fecha_creacion']
    can_delete = False
    
    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SolicitudPuntual)
class SolicitudPuntualAdmin(admin.ModelAdmin):
    list_display = [
        'titulo',
        'fecha_limite_badge',
        'activa_badge',
        'progreso_respuestas',
    ]
    
    list_filter = [
        'activa',
        'fecha_limite',
    ]
    
    search_fields = [
        'titulo',
        'descripcion',
    ]
    
    readonly_fields = [
        'fecha_creacion',
        'fecha_actualizacion',
    ]
    
    fieldsets = (
        ('Información', {
            'fields': ('titulo', 'descripcion'),
        }),
        ('Destinatarios', {
            'fields': ('dirigido_a_todas', 'unidades_especificas'),
        }),
        ('Fechas', {
            'fields': ('fecha_limite', 'fecha_creacion'),
        }),
        ('Estado', {
            'fields': ('activa', 'creada_por'),
        }),
    )
    
    filter_horizontal = ['unidades_especificas']
    inlines = [RespuestaSolicitudInline]
    
    def fecha_limite_badge(self, obj):
        if obj.es_vencida():
            return format_html(
                '<span style="background: #c62828; color: white; padding: 5px 10px; border-radius: 12px;">❌ Vencida</span>'
            )
        return format_html(
            '<span style="background: #28a745; color: white; padding: 5px 10px; border-radius: 12px;">✅ Vigente</span>'
        )
    fecha_limite_badge.short_description = 'Límite'
    
    def activa_badge(self, obj):
        color = '#28a745' if obj.activa else '#dc3545'
        texto = '✅ Activa' if obj.activa else '❌ Inactiva'
        return format_html(
            '<span style="background: {}; color: white; padding: 5px 10px; border-radius: 12px;">{}</span>',
            color,
            texto
        )
    activa_badge.short_description = 'Estado'
    
    def progreso_respuestas(self, obj):
        progreso = obj.get_progreso_respuestas()
        respuestas = obj.respuestas.count()
        unidades = obj.get_unidades_destinatarias().count()
        
        return format_html(
            '<div style="display: flex; align-items: center; gap: 10px;">'
            '<div style="width: 80px; height: 20px; background: #e0e0e0; border-radius: 10px; overflow: hidden;">'
            '<div style="width: {}%; height: 100%; background: #28a745;"></div>'
            '</div>'
            '<span>{}/{}</span>'
            '</div>',
            progreso,
            respuestas,
            unidades
        )
    progreso_respuestas.short_description = 'Progreso'


# ============================================================
# ADMIN PARA RESPUESTA SOLICITUD PUNTUAL
# ============================================================

@admin.register(RespuestaSolicitudPuntual)
class RespuestaSolicitudPuntualAdmin(admin.ModelAdmin):
    list_display = [
        'solicitud_titulo',
        'unidad',
        'a_tiempo_badge',
        'fecha_creacion',
    ]
    
    list_filter = [
        'unidad',
        'fecha_creacion',
    ]
    
    search_fields = [
        'solicitud__titulo',
        'unidad__nombre',
    ]
    
    readonly_fields = [
        'solicitud',
        'unidad',
        'fecha_creacion',
        'fecha_actualizacion',
    ]
    
    fieldsets = (
        ('Solicitud', {
            'fields': ('solicitud', 'unidad'),
        }),
        ('Respuesta', {
            'fields': ('colaborador_responsable', 'nombre_informe', 'archivo_adjunto', 'observaciones'),
        }),
        ('Timestamps', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    def solicitud_titulo(self, obj):
        return obj.solicitud.titulo
    solicitud_titulo.short_description = 'Solicitud'
    
    def a_tiempo_badge(self, obj):
        if obj.es_a_tiempo():
            return format_html(
                '<span style="background: #28a745; color: white; padding: 5px 10px; border-radius: 12px;">✅</span>'
            )
        return format_html(
            '<span style="background: #c62828; color: white; padding: 5px 10px; border-radius: 12px;">❌</span>'
        )
    a_tiempo_badge.short_description = 'A tiempo'


# ============================================================
# SIGMA v2 — Nuevos modelos
# ============================================================

from .models import (
    EntidadFederada, AcuerdoFederacion, EventoFederado, PrediccionCumplimiento
)


class AcuerdoInline(admin.TabularInline):
    model = AcuerdoFederacion
    extra = 1
    fields = ('tipo_datos', 'direccion', 'activo', 'notas')


@admin.register(EntidadFederada)
class EntidadFederadaAdmin(admin.ModelAdmin):
    list_display  = ('nombre', 'url_base', 'estado', 'ultimo_sync', 'configurado_por')
    list_filter   = ('estado',)
    search_fields = ('nombre', 'url_base')
    readonly_fields = ('api_key_hash', 'ultimo_sync', 'fecha_creacion', 'fecha_actualizacion')
    inlines = [AcuerdoInline]


@admin.register(EventoFederado)
class EventoFederadoAdmin(admin.ModelAdmin):
    list_display  = ('entidad', 'tipo', 'procesado', 'recibido_en')
    list_filter   = ('tipo', 'procesado', 'entidad')
    readonly_fields = ('entidad', 'tipo', 'payload', 'recibido_en')


@admin.register(PrediccionCumplimiento)
class PrediccionCumplimientoAdmin(admin.ModelAdmin):
    list_display  = ('unidad', 'nivel', 'porcentaje', 'entregas_total', 'entregas_tiempo', 'calculado_en')
    list_filter   = ('nivel',)
    readonly_fields = ('calculado_en',)
    ordering      = ('nivel', 'porcentaje')