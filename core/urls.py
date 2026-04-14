"""
SIGMA — Rutas de la aplicación core.
Todo requiere autenticación. No hay rutas públicas.
"""

from django.urls import path
from . import views
from . import vaciado_views
from . import estructura_views
from . import admin_views
from . import comunicado_views
from . import auditoria_views
from . import busqueda_views
from . import calendario_views
from . import evento_views
from . import drive_views
from . import auth_views
from . import federacion_views

urlpatterns = [
    # ── Inicio / Auth ──────────────────────────────────────────────────────
    path('', views.home, name='home'),
    path('logout/', views.cerrar_sesion, name='cerrar_sesion'),
    path('perfil/2fa/', auth_views.setup_2fa, name='setup_2fa'),
    path('verificar-documento/<str:token>/', views.verificar_documento, name='verificar_documento'),

    # ── Visores / Dashboard ────────────────────────────────────────────────
    path('visor-maestro/', views.visor_maestro, name='visor_maestro'),
    path('panel-graficos/', views.panel_graficos, name='panel_graficos'),

    # ── Entregas ───────────────────────────────────────────────────────────
    path('subir/', views.subir_entrega, name='subir_entrega'),
    path('editar/<int:pk>/', views.editar_entrega, name='editar_entrega'),
    path('mis-entregas/', views.mis_entregas, name='mis_entregas'),
    path('historial-entrega/<int:entrega_id>/', views.historial_entrega, name='historial_entrega'),

    # ── Solicitudes puntuales ──────────────────────────────────────────────
    path('bandeja-solicitudes/', views.bandeja_solicitudes, name='bandeja_solicitudes'),
    path('responder-solicitud/<int:solicitud_id>/', views.responder_solicitud, name='responder_solicitud'),
    path('detalle-solicitud/<int:solicitud_id>/', views.detalle_solicitud, name='detalle_solicitud'),

    # ── Archivos ───────────────────────────────────────────────────────────
    path('ver-archivo/<int:entrega_id>/', views.ver_archivo, name='ver_archivo'),
    path('descargar-archivo/<int:entrega_id>/', views.descargar_archivo, name='descargar_archivo'),
    path('info-archivo/<int:entrega_id>/', views.obtener_info_archivo, name='info_archivo'),

    # ── Exportación ────────────────────────────────────────────────────────
    path('exportar-excel/', views.exportar_entregas_excel, name='exportar_excel'),
    path('exportar-pdf/', views.exportar_entregas_pdf, name='exportar_pdf'),

    # ── Unidades / Administración ──────────────────────────────────────────
    path('detalle-unidad/<int:unidad_id>/', views.detalle_unidad, name='detalle_unidad'),
    path('panel-admin/', views.panel_administracion, name='panel_admin'),

    # ── Admin personalizado ────────────────────────────────────────────────
    path('admin-panel/', admin_views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/usuarios/', admin_views.lista_usuarios, name='lista_usuarios'),
    path('admin-panel/usuarios/nuevo/', admin_views.crear_usuario, name='crear_usuario'),
    path('admin-panel/usuarios/<int:pk>/editar/', admin_views.editar_usuario, name='editar_usuario'),
    path('admin-panel/usuarios/<int:pk>/eliminar/', admin_views.eliminar_usuario, name='eliminar_usuario'),
    path('admin-panel/backup/', admin_views.backup_manual, name='backup_manual'),
    path('mi-perfil/', admin_views.mi_perfil, name='mi_perfil'),

    # ── Estructura Organizativa ────────────────────────────────────────────
    path('estructura/', estructura_views.lista_estructura, name='lista_estructura'),
    path('estructura/nueva/', estructura_views.crear_unidad, name='crear_unidad'),
    path('estructura/<int:pk>/editar/', estructura_views.editar_unidad, name='editar_unidad'),
    path('estructura/<int:pk>/eliminar/', estructura_views.eliminar_unidad, name='eliminar_unidad'),

    # ── Comunicados ────────────────────────────────────────────────────────
    path('comunicados/', comunicado_views.lista_comunicados, name='lista_comunicados'),
    path('comunicados/<int:pk>/', comunicado_views.detalle_comunicado, name='detalle_comunicado'),
    path('comunicados/admin/', comunicado_views.admin_lista_comunicados, name='admin_lista_comunicados'),
    path('comunicados/nuevo/', comunicado_views.crear_comunicado, name='crear_comunicado'),
    path('comunicados/<int:pk>/editar/', comunicado_views.editar_comunicado, name='editar_comunicado'),
    path('comunicados/<int:pk>/eliminar/', comunicado_views.eliminar_comunicado, name='eliminar_comunicado'),

    # ── Auditoría ──────────────────────────────────────────────────────────
    path('auditoria/', auditoria_views.lista_auditoria, name='lista_auditoria'),

    # ── Búsqueda global ────────────────────────────────────────────────────
    path('busqueda/', busqueda_views.busqueda_global, name='busqueda_global'),
    path('busqueda/live/', busqueda_views.busqueda_live, name='busqueda_live'),

    # ── Calendario de vencimientos ─────────────────────────────────────────
    path('calendario/', calendario_views.calendario_vencimientos, name='calendario_vencimientos'),

    # ── Eventos del Calendario (API JSON) ──────────────────────────────────
    path('eventos/api/',               evento_views.api_eventos,          name='api_eventos'),
    path('eventos/crear/',             evento_views.api_crear_evento,     name='api_crear_evento'),
    path('eventos/<int:pk>/',          evento_views.api_detalle_evento,   name='api_detalle_evento'),
    path('eventos/<int:pk>/editar/',   evento_views.api_editar_evento,    name='api_editar_evento'),
    path('eventos/<int:pk>/eliminar/', evento_views.api_eliminar_evento,  name='api_eliminar_evento'),

    # ── Drive de documentos ────────────────────────────────────────────────
    path('drive/',                          drive_views.drive_home,          name='drive_home'),
    path('drive/subir/',                    drive_views.subir_documento,     name='subir_documento'),
    path('drive/documento/<int:pk>/',       drive_views.ver_documento,       name='drive_documento'),
    path('drive/documento/<int:pk>/version/', drive_views.nueva_version,     name='nueva_version'),
    path('drive/documento/<int:pk>/eliminar/', drive_views.eliminar_documento, name='eliminar_documento'),
    path('drive/descargar/<int:pk>/',       drive_views.descargar_documento, name='descargar_documento'),
    path('drive/version/<int:pk>/descargar/', drive_views.descargar_version, name='descargar_version'),
    path('drive/version/<int:pk>/restaurar/', drive_views.restaurar_version, name='restaurar_version'),
    path('drive/carpeta/nueva/',            drive_views.crear_carpeta,       name='crear_carpeta'),
    path('drive/carpeta/<int:pk>/eliminar/', drive_views.eliminar_carpeta,   name='eliminar_carpeta'),
    path('drive/version/<int:pk>/inline/', drive_views.servir_version_inline, name='servir_version_inline'),
    path('drive/documento/<int:pk>/visor/', drive_views.visor_documento,     name='visor_documento'),
    path('drive/version/<int:pk>/editar/', drive_views.editar_texto_drive,   name='editar_texto_drive'),
    path('drive/crear-documento/',          drive_views.crear_documento_vacio, name='crear_documento_vacio'),
    path('drive/documento/<int:pk>/mover/', drive_views.mover_documento,      name='mover_documento'),
    path('drive/subida-rapida/',            drive_views.subida_rapida,        name='subida_rapida'),

    # OnlyOffice Document Server
    path('onlyoffice-proxy/<path:path>',                   drive_views.onlyoffice_proxy,    name='onlyoffice_proxy'),
    path('drive/version/<int:pk>/onlyoffice-download/',    drive_views.onlyoffice_download,  name='onlyoffice_download'),
    path('drive/documento/<int:pk>/onlyoffice-config/',    drive_views.onlyoffice_config,   name='onlyoffice_config'),
    path('drive/documento/<int:pk>/onlyoffice-callback/',  drive_views.onlyoffice_callback, name='onlyoffice_callback'),

    # ── Federación Inter-Institucional ────────────────────────────────────
    path('federacion/', federacion_views.lista_federacion, name='lista_federacion'),
    path('federacion/nueva/', federacion_views.nueva_entidad_federada, name='nueva_entidad_federada'),
    path('federacion/<int:pk>/', federacion_views.detalle_entidad_federada, name='detalle_entidad_federada'),
    path('federacion/<int:pk>/revocar/', federacion_views.revocar_federacion, name='revocar_federacion'),

    # ── Auditoría ──────────────────────────────────────────────────────────
    path('auditoria/verificar-integridad/', auditoria_views.verificar_integridad, name='verificar_integridad'),

    # ── Vaciado de Información ─────────────────────────────────────────────
    path('vaciado/', vaciado_views.lista_vaciados, name='lista_vaciados'),
    path('vaciado/nuevo/', vaciado_views.crear_vaciado, name='crear_vaciado'),
    path('vaciado/<int:pk>/editar/', vaciado_views.editar_vaciado, name='editar_vaciado'),
    path('vaciado/<int:pk>/detalle/', vaciado_views.detalle_vaciado, name='detalle_vaciado'),
    path('vaciado/<int:pk>/toggle/', vaciado_views.cambiar_estado_vaciado, name='toggle_vaciado'),
    path('vaciado/mis-vaciados/', vaciado_views.mis_vaciados, name='mis_vaciados_vaciado'),
    path('vaciado/<int:pk>/responder/', vaciado_views.responder_vaciado, name='responder_vaciado'),
    path('vaciado/respuesta/<int:respuesta_id>/', vaciado_views.ver_respuesta_vaciado, name='ver_respuesta_vaciado'),
]
