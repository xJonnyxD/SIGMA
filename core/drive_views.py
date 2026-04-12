"""
SIGMA — Drive de documentos con control de versiones.

Permite subir documentos, organizarlos en carpetas, y mantener
un historial completo de versiones con restauración non-destructiva.
"""

import hashlib
import io
import json
import logging
import mimetypes
import urllib.parse
import urllib.request

from django.core.paginator import Paginator

import jwt

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files import File
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)

from .decorators import admin_required
from .models import (
    CarpetaDrive, DocumentoDrive, UnidadOrganizativa, VersionDocumento,
)
from .utils_auditoria import log_auditoria


# ─── Helpers de acceso remoto (ngrok) ────────────────────────────────────────


def _is_remote_request(request):
    """Detecta si el request viene a través de un túnel público (Cloudflare/ngrok)."""
    host = request.get_host().lower()
    return 'trycloudflare.com' in host or 'ngrok' in host


# ─── Helpers de permisos ─────────────────────────────────────────────────────

def _puede_ver(user, doc):
    """¿Puede este usuario ver el documento?"""
    if user.is_staff or user.is_superuser:
        return True
    if doc.es_publico:
        return True
    if doc.creado_por == user:
        return True
    unidad_user = getattr(getattr(user, 'colaborador', None), 'unidad', None)
    if doc.unidad and unidad_user and doc.unidad == unidad_user:
        return True
    return False


def _puede_editar(user, doc):
    """¿Puede editar/eliminar el documento?"""
    return user.is_staff or user.is_superuser or doc.creado_por == user


def _qs_visible(user):
    """QuerySet base de documentos visibles para el usuario."""
    qs = DocumentoDrive.objects.select_related(
        'carpeta', 'creado_por', 'unidad',
    ).prefetch_related('versiones')
    if user.is_staff or user.is_superuser:
        return qs
    unidad = getattr(getattr(user, 'colaborador', None), 'unidad', None)
    filtro = Q(es_publico=True) | Q(creado_por=user)
    if unidad:
        filtro |= Q(unidad=unidad)
    return qs.filter(filtro)


# ─── Vistas principales ───────────────────────────────────────────────────────

@login_required
def drive_home(request):
    """Vista principal — lista carpetas y documentos."""
    q          = request.GET.get('q', '').strip()
    carpeta_pk = request.GET.get('carpeta', '').strip()
    es_admin   = request.user.is_staff or request.user.is_superuser

    docs_qs = _qs_visible(request.user)

    if q:
        docs_qs = docs_qs.filter(
            Q(titulo__icontains=q)      |
            Q(descripcion__icontains=q) |
            Q(etiquetas__icontains=q)
        )

    carpeta_activa = None
    if carpeta_pk:
        carpeta_activa = get_object_or_404(CarpetaDrive, pk=carpeta_pk)
        docs_qs = docs_qs.filter(carpeta=carpeta_activa)

    docs_qs  = docs_qs.order_by('-fecha_creacion')
    carpetas = CarpetaDrive.objects.all().order_by('nombre')
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre') if es_admin else []

    total_docs = docs_qs.count()
    paginator = Paginator(docs_qs, 24)
    page = paginator.get_page(request.GET.get('page', 1))

    # Querystring sin 'page' para paginación
    params = request.GET.copy()
    params.pop('page', None)
    querystring = f'&{params.urlencode()}' if params.urlencode() else ''

    return render(request, 'core/drive/home.html', {
        'page':           page,
        'carpetas':       carpetas,
        'carpeta_activa': carpeta_activa,
        'q':              q,
        'es_admin':       es_admin,
        'unidades':       unidades,
        'total_docs':     total_docs,
        'querystring':    querystring,
    })


@login_required
def ver_documento(request, pk):
    """Detalle de un documento con historial de versiones."""
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_ver(request.user, doc):
        messages.error(request, 'No tienes permiso para ver este documento.')
        return redirect('drive_home')

    versiones      = doc.versiones.order_by('-numero_version').select_related('subido_por')
    version_actual = versiones.first()
    puede_editar   = _puede_editar(request.user, doc)
    es_admin       = request.user.is_staff or request.user.is_superuser

    return render(request, 'core/drive/documento.html', {
        'doc':            doc,
        'versiones':      versiones,
        'version_actual': version_actual,
        'puede_editar':   puede_editar,
        'es_admin':       es_admin,
        'etiquetas':      doc.get_etiquetas_lista(),
    })


@login_required
def subir_documento(request):
    """Sube un nuevo documento con su primera versión."""
    es_admin = request.user.is_staff or request.user.is_superuser
    carpetas = CarpetaDrive.objects.all().order_by('nombre')
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre') if es_admin else []

    if request.method == 'POST':
        titulo  = request.POST.get('titulo', '').strip()
        archivo = request.FILES.get('archivo')

        if not titulo:
            messages.error(request, 'El título es obligatorio.')
            return render(request, 'core/drive/subir.html', {
                'carpetas': carpetas, 'unidades': unidades, 'es_admin': es_admin,
            })
        if not archivo:
            messages.error(request, 'Debes adjuntar un archivo.')
            return render(request, 'core/drive/subir.html', {
                'carpetas': carpetas, 'unidades': unidades, 'es_admin': es_admin,
            })

        mime, _ = mimetypes.guess_type(archivo.name)
        mime    = mime or 'application/octet-stream'

        carpeta = None
        if request.POST.get('carpeta'):
            carpeta = CarpetaDrive.objects.filter(pk=request.POST['carpeta']).first()

        unidad = None
        if es_admin:
            if request.POST.get('unidad'):
                unidad = UnidadOrganizativa.objects.filter(pk=request.POST['unidad']).first()
        else:
            unidad = getattr(getattr(request.user, 'colaborador', None), 'unidad', None)

        doc = DocumentoDrive.objects.create(
            titulo      = titulo,
            descripcion = request.POST.get('descripcion', '').strip(),
            carpeta     = carpeta,
            etiquetas   = request.POST.get('etiquetas', '').strip(),
            unidad      = unidad,
            es_publico  = 'es_publico' in request.POST,
            creado_por  = request.user,
        )

        VersionDocumento.objects.create(
            documento      = doc,
            numero_version = 1,
            archivo        = archivo,
            nombre_archivo = archivo.name,
            tamaño_bytes   = archivo.size,
            tipo_mime      = mime,
            notas          = request.POST.get('notas_version', '').strip(),
            subido_por     = request.user,
        )

        log_auditoria(request, 'crear', 'drive', f'Documento subido: "{titulo}"')
        messages.success(request, f'Documento "{titulo}" subido correctamente. ¡Versión 1 creada!')
        return redirect('drive_documento', pk=doc.pk)

    return render(request, 'core/drive/subir.html', {
        'carpetas': carpetas,
        'unidades': unidades,
        'es_admin': es_admin,
    })


@login_required
def nueva_version(request, pk):
    """Sube una nueva versión de un documento existente."""
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_editar(request.user, doc):
        messages.error(request, 'No tienes permiso para editar este documento.')
        return redirect('drive_documento', pk=pk)

    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if not archivo:
            messages.error(request, 'Debes adjuntar un archivo.')
            return redirect('drive_documento', pk=pk)

        ultimo_num = (
            doc.versiones
            .order_by('-numero_version')
            .values_list('numero_version', flat=True)
            .first()
        ) or 0
        nuevo_num = ultimo_num + 1

        mime, _ = mimetypes.guess_type(archivo.name)
        mime    = mime or 'application/octet-stream'

        VersionDocumento.objects.create(
            documento      = doc,
            numero_version = nuevo_num,
            archivo        = archivo,
            nombre_archivo = archivo.name,
            tamaño_bytes   = archivo.size,
            tipo_mime      = mime,
            notas          = request.POST.get('notas', '').strip(),
            subido_por     = request.user,
        )

        log_auditoria(request, 'editar', 'drive',
                      f'Nueva versión: "{doc.titulo}" v{nuevo_num}')
        messages.success(request, f'Nueva versión v{nuevo_num} subida correctamente.')

    return redirect('drive_documento', pk=pk)


# ─── Descarga ─────────────────────────────────────────────────────────────────

@login_required
def descargar_documento(request, pk):
    """Descarga la versión más reciente del documento."""
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_ver(request.user, doc):
        raise Http404
    version = doc.versiones.order_by('-numero_version').first()
    if not version or not version.archivo:
        raise Http404
    return FileResponse(
        version.archivo.open('rb'),
        as_attachment=True,
        filename=version.nombre_archivo,
    )


@login_required
def descargar_version(request, pk):
    """Descarga una versión específica por pk de VersionDocumento."""
    ver = get_object_or_404(VersionDocumento, pk=pk)
    if not _puede_ver(request.user, ver.documento):
        raise Http404
    return FileResponse(
        ver.archivo.open('rb'),
        as_attachment=True,
        filename=ver.nombre_archivo,
    )


# ─── Restaurar versión ────────────────────────────────────────────────────────

@login_required
@require_POST
def restaurar_version(request, pk):
    """
    Restaura una versión anterior creando una nueva versión a partir de ella.
    Esta operación es non-destructiva: las versiones anteriores no se eliminan.
    """
    ver_antigua = get_object_or_404(VersionDocumento, pk=pk)
    doc         = ver_antigua.documento

    if not _puede_editar(request.user, doc):
        messages.error(request, 'No tienes permiso para restaurar versiones.')
        return redirect('drive_documento', pk=doc.pk)

    ultimo_num = (
        doc.versiones
        .order_by('-numero_version')
        .values_list('numero_version', flat=True)
        .first()
    ) or 0
    nuevo_num = ultimo_num + 1

    try:
        with ver_antigua.archivo.open('rb') as f:
            nueva = VersionDocumento(
                documento      = doc,
                numero_version = nuevo_num,
                nombre_archivo = ver_antigua.nombre_archivo,
                tamaño_bytes   = ver_antigua.tamaño_bytes,
                tipo_mime      = ver_antigua.tipo_mime,
                notas          = f'Restaurada desde v{ver_antigua.numero_version}',
                subido_por     = request.user,
            )
            nueva.archivo.save(
                ver_antigua.nombre_archivo,
                File(f),
                save=True,
            )
        log_auditoria(request, 'editar', 'drive',
                      f'Versión restaurada: "{doc.titulo}" v{ver_antigua.numero_version} -> v{nuevo_num}')
        messages.success(
            request,
            f'Versión v{ver_antigua.numero_version} restaurada como v{nuevo_num}.'
        )
    except Exception as exc:
        messages.error(request, f'Error al restaurar la versión: {exc}')

    return redirect('drive_documento', pk=doc.pk)


# ─── Eliminar ─────────────────────────────────────────────────────────────────

@login_required
@require_POST
def eliminar_documento(request, pk):
    """Elimina un documento y todos sus archivos (admin o creador)."""
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_editar(request.user, doc):
        messages.error(request, 'No tienes permiso para eliminar este documento.')
        return redirect('drive_documento', pk=pk)

    for ver in doc.versiones.all():
        try:
            ver.archivo.delete(save=False)
        except Exception:
            pass

    titulo = doc.titulo
    doc.delete()
    log_auditoria(request, 'eliminar', 'drive', f'Documento eliminado: "{titulo}"')
    messages.success(request, f'Documento "{titulo}" eliminado permanentemente.')
    return redirect('drive_home')


# ─── Carpetas (admin) ─────────────────────────────────────────────────────────

@admin_required
def crear_carpeta(request):
    """Crea una nueva carpeta (solo administradores)."""
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        if not nombre:
            messages.error(request, 'El nombre de la carpeta es obligatorio.')
            return redirect('drive_home')
        CarpetaDrive.objects.create(
            nombre      = nombre,
            descripcion = request.POST.get('descripcion', '').strip(),
            icono       = request.POST.get('icono', '📁').strip() or '📁',
            color       = request.POST.get('color', '#3b82f6').strip() or '#3b82f6',
            creada_por  = request.user,
        )
        messages.success(request, f'Carpeta "{nombre}" creada.')
    return redirect('drive_home')


@admin_required
@require_POST
def eliminar_carpeta(request, pk):
    """Elimina una carpeta vacía (los documentos pasan a la raíz)."""
    carpeta = get_object_or_404(CarpetaDrive, pk=pk)
    # Mover documentos a raíz
    carpeta.documentos.update(carpeta=None)
    nombre = carpeta.nombre
    carpeta.delete()
    messages.success(request, f'Carpeta "{nombre}" eliminada. Los documentos quedaron en la raíz.')
    return redirect('drive_home')


# ─── Visor en línea ───────────────────────────────────────────────────────────

@login_required
def servir_version_inline(request, pk):
    """
    Sirve el archivo de una versión de forma inline (sin forzar descarga).
    Permite que el navegador muestre PDFs, imágenes, video y audio directamente.
    """
    ver = get_object_or_404(VersionDocumento, pk=pk)
    if not _puede_ver(request.user, ver.documento):
        raise Http404
    mime = ver.tipo_mime or 'application/octet-stream'
    response = FileResponse(ver.archivo.open('rb'), content_type=mime)
    # inline → el navegador renderiza; no fuerza descarga
    response['Content-Disposition'] = f'inline; filename="{ver.nombre_archivo}"'
    return response


@login_required
@xframe_options_exempt
def visor_documento(request, pk):
    """
    Visor en línea de un documento.
    Detecta el tipo de archivo y muestra el visor adecuado:
    - PDF / imagen / video / audio → embed/tag HTML nativo
    - Office (Word/Excel/PPT)      → iframe con Microsoft Office Online (requiere URL pública)
    - Texto / código               → renderizado con highlight.js
    - Otros                        → prompt de descarga
    """
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_ver(request.user, doc):
        messages.error(request, 'No tienes permiso para ver este documento.')
        return redirect('drive_home')

    versiones = doc.versiones.order_by('-numero_version').select_related('subido_por')
    version   = versiones.first()

    # Versión específica solicitada via ?version=<pk>
    ver_pk = request.GET.get('version')
    if ver_pk:
        version = get_object_or_404(VersionDocumento, pk=ver_pk, documento=doc)

    if not version or not version.archivo:
        messages.error(request, 'Este documento no tiene archivo adjunto.')
        return redirect('drive_documento', pk=pk)

    inline_url = reverse('servir_version_inline', kwargs={'pk': version.pk})

    # Construir URLs de Office Online si hay base URL pública configurada
    base_url         = getattr(settings, 'SIGMA_PUBLIC_BASE_URL', '').rstrip('/')
    office_viewer_url = None
    office_editor_url = None
    if version.es_office() and base_url:
        file_public_url  = f'{base_url}{version.archivo.url}'
        encoded          = urllib.parse.quote(file_public_url, safe='')
        office_viewer_url = f'https://view.officeapps.live.com/op/view.aspx?src={encoded}'
        office_editor_url = f'https://view.officeapps.live.com/op/edit.aspx?src={encoded}'

    # OnlyOffice Document Server (prioridad sobre Office Online)
    onlyoffice_url = getattr(settings, 'ONLYOFFICE_URL', '').rstrip('/')
    oo_available   = bool(onlyoffice_url) and version.es_office()

    # Si acceden desde fuera (ngrok), usar proxy Django para OnlyOffice
    is_remote = _is_remote_request(request)
    if oo_available and is_remote:
        # El navegador remoto no puede acceder a localhost:8080.
        # Usamos Django como proxy: /onlyoffice-proxy/ reenvía al servidor local.
        # ngrok siempre usa HTTPS aunque Django vea HTTP (TLS termina en ngrok)
        onlyoffice_url = f'https://{request.get_host()}/onlyoffice-proxy'

    return render(request, 'core/drive/visor.html', {
        'doc':               doc,
        'version':           version,
        'versiones':         versiones,
        'inline_url':        inline_url,
        'office_viewer_url': office_viewer_url,
        'office_editor_url': office_editor_url,
        'puede_editar':      _puede_editar(request.user, doc),
        'tiene_public_url':  bool(base_url),
        'onlyoffice_url':    onlyoffice_url if oo_available else '',
    })


# ─── Editor de texto en línea ─────────────────────────────────────────────────

@login_required
def editar_texto_drive(request, pk):
    """
    Editor simple para archivos de texto plano (.txt, .md, .csv, .json, etc.).
    Guarda los cambios como una nueva versión del documento.
    """
    ver = get_object_or_404(VersionDocumento, pk=pk)
    doc = ver.documento

    if not _puede_editar(request.user, doc):
        messages.error(request, 'No tienes permiso para editar este documento.')
        return redirect('drive_documento', pk=doc.pk)

    if not ver.es_texto():
        messages.error(request, 'Solo se pueden editar archivos de texto en línea.')
        return redirect('drive_documento', pk=doc.pk)

    if request.method == 'POST':
        contenido     = request.POST.get('contenido', '')
        content_bytes = contenido.encode('utf-8')

        ultimo_num = (
            doc.versiones
               .order_by('-numero_version')
               .values_list('numero_version', flat=True)
               .first()
        ) or 0
        nuevo_num = ultimo_num + 1

        nueva = VersionDocumento(
            documento      = doc,
            numero_version = nuevo_num,
            nombre_archivo = ver.nombre_archivo,
            tamaño_bytes   = len(content_bytes),
            tipo_mime      = ver.tipo_mime or 'text/plain',
            notas          = request.POST.get('notas', 'Editado en línea vía SIGMA').strip(),
            subido_por     = request.user,
        )
        nueva.archivo.save(
            ver.nombre_archivo,
            File(io.BytesIO(content_bytes)),
            save=True,
        )
        log_auditoria(request, 'editar', 'drive',
                      f'Editado en línea: "{doc.titulo}" v{nuevo_num}')
        messages.success(request, f'✅ Cambios guardados como versión v{nuevo_num}.')
        return redirect('drive_documento', pk=doc.pk)

    # Leer contenido actual
    try:
        with ver.archivo.open('rb') as f:
            contenido = f.read().decode('utf-8', errors='replace')
    except Exception:
        contenido = ''

    return render(request, 'core/drive/editor_texto.html', {
        'doc':       doc,
        'version':   ver,
        'contenido': contenido,
    })


# ═══════════════════════════════════════════════════════════════════════════════
# OnlyOffice Document Server — Integración
# ═══════════════════════════════════════════════════════════════════════════════

def _onlyoffice_file_type(nombre):
    """Retorna el fileType para OnlyOffice a partir del nombre de archivo."""
    ext = nombre.rsplit('.', 1)[-1].lower() if '.' in nombre else ''
    return ext


def _onlyoffice_document_type(nombre):
    """Retorna el documentType: word, cell, slide."""
    ext = nombre.rsplit('.', 1)[-1].lower() if '.' in nombre else ''
    WORD  = {'doc', 'docx', 'odt', 'rtf', 'txt', 'html', 'htm', 'epub', 'pdf'}
    CELL  = {'xls', 'xlsx', 'ods', 'csv'}
    SLIDE = {'ppt', 'pptx', 'odp'}
    if ext in WORD:
        return 'word'
    if ext in CELL:
        return 'cell'
    if ext in SLIDE:
        return 'slide'
    return 'word'


def _onlyoffice_sign(payload):
    """Firma un payload con JWT usando ONLYOFFICE_JWT_SECRET."""
    secret = getattr(settings, 'ONLYOFFICE_JWT_SECRET', '')
    if not secret:
        return None
    return jwt.encode(payload, secret, algorithm='HS256')


def _onlyoffice_doc_key(version):
    """
    Genera una clave única e inmutable para una versión de documento.
    OnlyOffice usa esta clave para cachear — debe cambiar cuando el archivo cambia.
    Incluye fecha de creación para invalidar caché si se re-sube el mismo archivo.
    """
    ts = str(version.fecha_creacion.timestamp()) if version.fecha_creacion else ''
    raw = f'{version.pk}-{version.numero_version}-{version.tamaño_bytes}-{ts}'
    return hashlib.md5(raw.encode()).hexdigest()[:20]


@xframe_options_exempt
def onlyoffice_proxy(request, path=''):
    """
    Proxy reverso para OnlyOffice Document Server.
    Permite que usuarios remotos (vía ngrok) carguen el SDK JS y assets
    de OnlyOffice a través de Django, sin necesitar un segundo túnel.
    """
    oo_url = getattr(settings, 'ONLYOFFICE_URL', '').rstrip('/')
    if not oo_url:
        return HttpResponse('OnlyOffice no configurado', status=503)

    target_url = f'{oo_url}/{path}'
    if request.META.get('QUERY_STRING'):
        target_url += f'?{request.META["QUERY_STRING"]}'

    try:
        req = urllib.request.Request(target_url)
        # Copiar headers relevantes
        for header in ('Accept', 'Accept-Language', 'Content-Type'):
            val = request.META.get(f'HTTP_{header.upper().replace("-", "_")}', '')
            if val:
                req.add_header(header, val)

        if request.method == 'POST':
            req.data = request.body
            req.method = 'POST'

        with urllib.request.urlopen(req, timeout=30) as resp:
            content = resp.read()
            content_type = resp.headers.get('Content-Type', 'application/octet-stream')
            response = HttpResponse(content, content_type=content_type)
            # Copiar headers de cache
            for h in ('Cache-Control', 'ETag', 'Last-Modified'):
                val = resp.headers.get(h)
                if val:
                    response[h] = val
            return response
    except Exception as e:
        logger.error('OnlyOffice proxy error: %s', e)
        return HttpResponse(f'Error proxy: {e}', status=502)


def onlyoffice_download(request, pk):
    """
    Sirve el archivo para que OnlyOffice Document Server lo descargue.
    No usa @login_required — la autenticación es vía JWT en query param.
    """
    oo_secret = getattr(settings, 'ONLYOFFICE_JWT_SECRET', '')
    token = request.GET.get('oo_token', '')

    if not oo_secret or not token:
        raise Http404

    try:
        jwt.decode(token, oo_secret, algorithms=['HS256'])
    except jwt.InvalidTokenError:
        raise Http404

    ver = get_object_or_404(VersionDocumento, pk=pk)
    mime = ver.tipo_mime or 'application/octet-stream'
    response = FileResponse(ver.archivo.open('rb'), content_type=mime)
    response['Content-Disposition'] = f'inline; filename="{ver.nombre_archivo}"'
    return response


@login_required
def onlyoffice_config(request, pk):
    """
    API endpoint que retorna la configuración JSON para el editor OnlyOffice.
    El frontend JS consume esto para inicializar DocsAPI.DocEditor.
    """
    oo_url      = getattr(settings, 'ONLYOFFICE_URL', '').rstrip('/')
    oo_secret   = getattr(settings, 'ONLYOFFICE_JWT_SECRET', '')
    callback_base = getattr(settings, 'ONLYOFFICE_CALLBACK_URL', '').rstrip('/')

    if not oo_url:
        return JsonResponse({'error': 'OnlyOffice no está configurado.'}, status=503)

    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_ver(request.user, doc):
        return JsonResponse({'error': 'Sin permiso.'}, status=403)

    versiones = doc.versiones.order_by('-numero_version')
    version   = versiones.first()

    ver_pk = request.GET.get('version')
    if ver_pk:
        version = get_object_or_404(VersionDocumento, pk=ver_pk, documento=doc)

    if not version or not version.archivo:
        return JsonResponse({'error': 'No hay archivo.'}, status=404)

    puede_editar = _puede_editar(request.user, doc)

    # Token JWT para que OnlyOffice descargue el archivo sin sesión
    download_token = _onlyoffice_sign({'version_pk': version.pk}) or ''

    # URL del archivo que OnlyOffice Document Server descargará
    # Debe ser accesible DESDE el contenedor Docker → usamos ONLYOFFICE_CALLBACK_URL
    download_path = reverse('onlyoffice_download', kwargs={'pk': version.pk})
    download_path += f'?oo_token={urllib.parse.quote(download_token)}'
    if callback_base:
        file_url = f'{callback_base}{download_path}'
    else:
        file_url = request.build_absolute_uri(download_path)

    # Callback donde OnlyOffice enviará el documento guardado
    callback_url = ''
    if puede_editar and callback_base:
        callback_url = f'{callback_base}{reverse("onlyoffice_callback", kwargs={"pk": doc.pk})}'
    elif puede_editar:
        callback_url = request.build_absolute_uri(
            reverse('onlyoffice_callback', kwargs={'pk': doc.pk})
        )

    config = {
        'document': {
            'fileType': _onlyoffice_file_type(version.nombre_archivo),
            'key':      _onlyoffice_doc_key(version),
            'title':    version.nombre_archivo,
            'url':      file_url,
            'permissions': {
                'comment':  puede_editar,
                'download': True,
                'edit':     puede_editar,
                'print':    True,
                'review':   puede_editar,
            },
        },
        'documentType': _onlyoffice_document_type(version.nombre_archivo),
        'editorConfig': {
            'callbackUrl': callback_url,
            'lang':        'es',
            'mode':        'edit' if puede_editar else 'view',
            'user': {
                'id':   str(request.user.pk),
                'name': request.user.get_full_name() or request.user.username,
            },
            'customization': {
                'autosave':  True,
                'chat':      False,
                'compactHeader': True,
                'feedback':  False,
                'forcesave': True,
                'help':      False,
                'hideRightMenu': False,
                'logo': {
                    'image': '',
                    'url':   '',
                },
            },
        },
        'height': '100%',
        'width':  '100%',
        'type':   'desktop',
    }

    # Firmar con JWT si hay secret configurado
    if oo_secret:
        config['token'] = _onlyoffice_sign(config)

    return JsonResponse(config)


@csrf_exempt
def onlyoffice_callback(request, pk):
    """
    Callback que OnlyOffice Document Server llama cuando el documento se guarda.
    No usa @login_required — la autenticación es vía JWT.

    Status codes de OnlyOffice:
      0 = no hay cambios
      1 = editándose
      2 = listo para guardar (descargar y crear versión)
      3 = error al guardar
      4 = cerrado sin cambios
      6 = forzando guardado
      7 = error al forzar guardado
    """
    if request.method != 'POST':
        return JsonResponse({'error': 0})

    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        logger.warning('OnlyOffice callback: body JSON inválido')
        return JsonResponse({'error': 0})

    # Validar JWT si hay secret configurado
    oo_secret = getattr(settings, 'ONLYOFFICE_JWT_SECRET', '')
    if oo_secret:
        token_str = body.get('token', '')
        if not token_str:
            # También puede venir en el header Authorization
            auth_header = request.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                token_str = auth_header[7:]

        if token_str:
            try:
                jwt.decode(token_str, oo_secret, algorithms=['HS256'])
            except jwt.InvalidTokenError as e:
                logger.warning('OnlyOffice callback: JWT inválido — %s', e)
                return JsonResponse({'error': 0})

    status = body.get('status', 0)

    # Status 2 (guardado) o 6 (forcesave) → descargar archivo y crear versión
    if status in (2, 6):
        download_url = body.get('url')
        if not download_url:
            logger.warning('OnlyOffice callback: status=%s pero sin URL de descarga', status)
            return JsonResponse({'error': 0})

        try:
            doc = DocumentoDrive.objects.get(pk=pk)
        except DocumentoDrive.DoesNotExist:
            return JsonResponse({'error': 0})

        # Descargar el archivo editado desde OnlyOffice
        try:
            req = urllib.request.Request(download_url)
            with urllib.request.urlopen(req, timeout=30) as resp:
                file_bytes = resp.read()
        except Exception as e:
            logger.error('OnlyOffice callback: error descargando archivo — %s', e)
            return JsonResponse({'error': 0})

        # Crear nueva versión
        version_actual = doc.versiones.order_by('-numero_version').first()
        nuevo_num = (version_actual.numero_version if version_actual else 0) + 1
        nombre = version_actual.nombre_archivo if version_actual else f'documento{nuevo_num}'
        mime = version_actual.tipo_mime if version_actual else 'application/octet-stream'

        # Obtener usuario que editó (si está en el body)
        user_id = None
        actions = body.get('actions', [])
        if actions and isinstance(actions, list):
            user_id = actions[0].get('userid')
        if not user_id:
            users = body.get('users', [])
            if users:
                user_id = users[0]

        from django.contrib.auth import get_user_model
        User = get_user_model()
        editor = None
        if user_id:
            try:
                editor = User.objects.get(pk=int(user_id))
            except (User.DoesNotExist, ValueError, TypeError):
                pass

        nueva = VersionDocumento(
            documento=doc,
            numero_version=nuevo_num,
            nombre_archivo=nombre,
            tamaño_bytes=len(file_bytes),
            tipo_mime=mime,
            notas='Editado vía OnlyOffice',
            subido_por=editor,
        )
        nueva.archivo.save(
            nombre,
            File(io.BytesIO(file_bytes)),
            save=True,
        )
        logger.info(
            'OnlyOffice callback: nueva versión v%s para doc #%s (%s)',
            nuevo_num, pk, nombre
        )

    return JsonResponse({'error': 0})


# ─── Crear documento vacío ───────────────────────────────────────────────────

_TIPO_INFO = {
    'docx': ('Nuevo documento Word',   'blank.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
    'xlsx': ('Nueva hoja de cálculo',   'blank.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
    'pptx': ('Nueva presentación',      'blank.pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation'),
    'txt':  ('Nuevo documento de texto', None,         'text/plain'),
    'md':   ('Nueva nota',              None,          'text/markdown'),
}


@login_required
def crear_documento_vacio(request):
    """Crea un documento vacío del tipo indicado y redirige al visor/editor."""
    tipo = request.GET.get('tipo', '').lower()
    if tipo not in _TIPO_INFO:
        messages.error(request, 'Tipo de documento no válido.')
        return redirect('drive_home')

    titulo_default, plantilla_nombre, mime = _TIPO_INFO[tipo]
    carpeta = None
    carpeta_pk = request.GET.get('carpeta', '')
    if carpeta_pk:
        carpeta = CarpetaDrive.objects.filter(pk=carpeta_pk).first()

    doc = DocumentoDrive.objects.create(
        titulo=titulo_default,
        carpeta=carpeta,
        es_publico=True,
        creado_por=request.user,
    )

    nombre_archivo = f'{titulo_default}.{tipo}'

    if plantilla_nombre:
        from pathlib import Path
        plantilla_path = Path(settings.BASE_DIR) / 'core' / 'static' / 'core' / 'plantillas' / plantilla_nombre
        with open(plantilla_path, 'rb') as f:
            contenido = f.read()
        archivo = File(io.BytesIO(contenido), name=nombre_archivo)
        tamaño = len(contenido)
    else:
        contenido = b''
        archivo = File(io.BytesIO(contenido), name=nombre_archivo)
        tamaño = 0

    VersionDocumento.objects.create(
        documento=doc,
        numero_version=1,
        archivo=archivo,
        nombre_archivo=nombre_archivo,
        tamaño_bytes=tamaño,
        tipo_mime=mime,
        notas='Documento creado desde Drive',
        subido_por=request.user,
    )

    log_auditoria(request, 'crear', 'drive', f'Documento creado: "{titulo_default}"')

    if tipo in ('txt', 'md'):
        version = doc.versiones.first()
        return redirect('editar_texto_drive', pk=version.pk)
    return redirect('visor_documento', pk=doc.pk)


# ─── Mover documento entre carpetas (AJAX) ──────────────────────────────────

@login_required
@require_POST
def mover_documento(request, pk):
    """Mueve un documento a otra carpeta (o a la raíz si carpeta_id es null)."""
    doc = get_object_or_404(DocumentoDrive, pk=pk)
    if not _puede_editar(request.user, doc):
        return JsonResponse({'error': 'Sin permiso.'}, status=403)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'JSON inválido.'}, status=400)

    carpeta_id = data.get('carpeta_id')
    carpeta_anterior = doc.carpeta

    if carpeta_id:
        carpeta = CarpetaDrive.objects.filter(pk=carpeta_id).first()
        if not carpeta:
            return JsonResponse({'error': 'Carpeta no encontrada.'}, status=404)
        doc.carpeta = carpeta
    else:
        doc.carpeta = None

    doc.save(update_fields=['carpeta'])

    origen = carpeta_anterior.nombre if carpeta_anterior else 'Raíz'
    destino = doc.carpeta.nombre if doc.carpeta else 'Raíz'
    log_auditoria(request, 'editar', 'drive', f'Documento "{doc.titulo}" movido de {origen} a {destino}')

    return JsonResponse({'ok': True, 'destino': destino})


# ─── Subida rápida (drag & drop desde escritorio) ───────────────────────────

@login_required
@require_POST
def subida_rapida(request):
    """Sube uno o más archivos rápidamente vía AJAX (drag & drop)."""
    archivos = request.FILES.getlist('archivos')
    if not archivos:
        return JsonResponse({'error': 'No se recibieron archivos.'}, status=400)

    carpeta = None
    carpeta_pk = request.POST.get('carpeta', '')
    if carpeta_pk:
        carpeta = CarpetaDrive.objects.filter(pk=carpeta_pk).first()

    es_admin = request.user.is_staff or request.user.is_superuser
    unidad = None
    if not es_admin:
        unidad = getattr(getattr(request.user, 'colaborador', None), 'unidad', None)

    creados = []
    for archivo in archivos:
        mime, _ = mimetypes.guess_type(archivo.name)
        mime = mime or 'application/octet-stream'
        titulo = archivo.name.rsplit('.', 1)[0] if '.' in archivo.name else archivo.name

        doc = DocumentoDrive.objects.create(
            titulo=titulo,
            carpeta=carpeta,
            unidad=unidad,
            es_publico=True,
            creado_por=request.user,
        )

        VersionDocumento.objects.create(
            documento=doc,
            numero_version=1,
            archivo=archivo,
            nombre_archivo=archivo.name,
            tamaño_bytes=archivo.size,
            tipo_mime=mime,
            notas='Subido vía arrastrar y soltar',
            subido_por=request.user,
        )

        log_auditoria(request, 'crear', 'drive', f'Documento subido (rápido): "{titulo}"')
        creados.append({'doc_id': doc.pk, 'titulo': titulo})

    return JsonResponse({'ok': True, 'creados': creados})
