"""
SIGMA — Panel de Administración personalizado.

Reemplaza el panel básico con un dashboard completo que incluye:
  - Dashboard con métricas y actividad reciente
  - Gestión de usuarios (CRUD)
  - Edición de perfil propio (para cualquier usuario autenticado)
"""

import logging
import subprocess
import os
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import super_admin_required
from .utils_auditoria import log_auditoria
from .models import (
    Colaborador, Entrega, PerfilUsuario,
    PlantillaVaciado, RespuestaVaciado, SolicitudPuntual, UnidadOrganizativa,
)

logger = logging.getLogger(__name__)


# ─── Dashboard ──────────────────────────────────────────────────────────────

@super_admin_required
def admin_dashboard(request):
    """Panel principal de administración."""
    # Estadísticas generales
    stats = {
        'usuarios': User.objects.count(),
        'colaboradores': Colaborador.objects.filter(activo=True).count(),
        'unidades': UnidadOrganizativa.objects.filter(activo=True).count(),
        'entregas': Entrega.objects.count(),
        'solicitudes_activas': SolicitudPuntual.objects.filter(activa=True).count(),
        'vaciados_activos': PlantillaVaciado.objects.filter(activo=True).count(),
    }

    # Actividad reciente
    ultimas_entregas = (
        Entrega.objects
        .select_related('unidad', 'colaborador_responsable__usuario')
        .order_by('-fecha_creacion')[:8]
    )
    ultimas_respuestas = (
        RespuestaVaciado.objects
        .select_related('plantilla', 'unidad', 'respondido_por')
        .filter(estado='enviado')
        .order_by('-fecha_envio')[:5]
    )

    # Unidades con más actividad
    top_unidades = (
        Entrega.objects
        .values('unidad__nombre')
        .annotate(total=Count('id'))
        .order_by('-total')[:5]
    )

    return render(request, 'core/admin/dashboard.html', {
        'stats': stats,
        'ultimas_entregas': ultimas_entregas,
        'ultimas_respuestas': ultimas_respuestas,
        'top_unidades': top_unidades,
    })


# ─── Gestión de usuarios ────────────────────────────────────────────────────

@super_admin_required
def lista_usuarios(request):
    """Lista todos los usuarios del sistema con su estado."""
    usuarios = (
        User.objects
        .select_related('perfil', 'colaborador__unidad')
        .order_by('first_name', 'last_name', 'username')
    )

    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        usuarios = usuarios.filter(
            username__icontains=busqueda
        ) | usuarios.filter(
            first_name__icontains=busqueda
        ) | usuarios.filter(
            last_name__icontains=busqueda
        )

    return render(request, 'core/admin/usuarios/lista.html', {
        'usuarios': usuarios,
        'busqueda': busqueda,
        'total': User.objects.count(),
    })


@super_admin_required
def crear_usuario(request):
    """Crea un nuevo usuario con su perfil y, opcionalmente, colaborador."""
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()
        is_staff = request.POST.get('is_staff') == '1'
        is_superuser = request.POST.get('is_superuser') == '1'

        # Validaciones
        if not username or not password:
            messages.error(request, 'Usuario y contraseña son obligatorios.')
            return render(request, 'core/admin/usuarios/form.html', {'unidades': unidades})

        if User.objects.filter(username=username).exists():
            messages.error(request, f'El usuario "{username}" ya existe.')
            return render(request, 'core/admin/usuarios/form.html', {'unidades': unidades})

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                first_name=first_name,
                last_name=last_name,
                email=email,
                password=password,
                is_staff=is_staff,
                is_superuser=is_superuser,
            )
            # PerfilUsuario se crea vía señal

            # Colaborador (opcional)
            cargo = request.POST.get('cargo', '').strip()
            unidad_id = request.POST.get('unidad') or None
            if cargo:
                unidad = None
                if unidad_id:
                    unidad = UnidadOrganizativa.objects.filter(pk=unidad_id).first()
                Colaborador.objects.create(
                    usuario=user,
                    cargo=cargo,
                    unidad=unidad,
                    telefono_personal=request.POST.get('telefono_personal', '').strip(),
                    telefono_oficina=request.POST.get('telefono_oficina', '').strip(),
                )

        messages.success(request, f'Usuario "{username}" creado correctamente.')
        logger.info('Usuario "%s" creado por %s', username, request.user)
        return redirect('lista_usuarios')

    return render(request, 'core/admin/usuarios/form.html', {'unidades': unidades})


@super_admin_required
def editar_usuario(request, pk):
    """Edita datos de un usuario existente."""
    usuario = get_object_or_404(User.objects.select_related('perfil', 'colaborador__unidad'), pk=pk)
    unidades = UnidadOrganizativa.activos.order_by('nivel', 'nombre')
    colaborador = getattr(usuario, 'colaborador', None)

    if request.method == 'POST':
        with transaction.atomic():
            usuario.first_name = request.POST.get('first_name', '').strip()
            usuario.last_name = request.POST.get('last_name', '').strip()
            usuario.email = request.POST.get('email', '').strip()
            usuario.is_staff = request.POST.get('is_staff') == '1'
            # Solo super puede cambiar superuser a otros
            if not usuario.pk == request.user.pk:
                usuario.is_superuser = request.POST.get('is_superuser') == '1'

            nueva_pass = request.POST.get('password', '').strip()
            if nueva_pass:
                usuario.set_password(nueva_pass)

            usuario.save()

            # Actualizar colaborador
            cargo = request.POST.get('cargo', '').strip()
            unidad_id = request.POST.get('unidad') or None
            unidad = UnidadOrganizativa.objects.filter(pk=unidad_id).first() if unidad_id else None

            if cargo:
                if colaborador:
                    colaborador.cargo = cargo
                    colaborador.unidad = unidad
                    colaborador.telefono_personal = request.POST.get('telefono_personal', '').strip()
                    colaborador.telefono_oficina = request.POST.get('telefono_oficina', '').strip()
                    colaborador.save()
                else:
                    Colaborador.objects.create(
                        usuario=usuario,
                        cargo=cargo,
                        unidad=unidad,
                        telefono_personal=request.POST.get('telefono_personal', '').strip(),
                        telefono_oficina=request.POST.get('telefono_oficina', '').strip(),
                    )

        messages.success(request, f'Usuario "{usuario.username}" actualizado.')
        return redirect('lista_usuarios')

    return render(request, 'core/admin/usuarios/form.html', {
        'usuario': usuario,
        'colaborador': colaborador,
        'unidades': unidades,
        'editando': True,
    })


@super_admin_required
@require_POST
def eliminar_usuario(request, pk):
    """Elimina un usuario (no permite eliminar al propio usuario)."""
    usuario = get_object_or_404(User, pk=pk)

    if usuario.pk == request.user.pk:
        messages.error(request, 'No puedes eliminar tu propio usuario.')
        return redirect('lista_usuarios')

    nombre = usuario.get_full_name() or usuario.username
    usuario.delete()
    messages.success(request, f'Usuario "{nombre}" eliminado.')
    logger.info('Usuario "%s" eliminado por %s', nombre, request.user)
    return redirect('lista_usuarios')


# ─── Perfil propio (cualquier usuario autenticado) ──────────────────────────

@login_required
def mi_perfil(request):
    """El usuario edita su propio perfil (foto, bio, teléfono)."""
    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=request.user)
    colaborador = getattr(request.user, 'colaborador', None)

    if request.method == 'POST':
        # Datos básicos del User
        request.user.first_name = request.POST.get('first_name', '').strip()
        request.user.last_name = request.POST.get('last_name', '').strip()
        request.user.email = request.POST.get('email', '').strip()
        request.user.save()

        # Perfil
        perfil.telefono       = request.POST.get('telefono', '').strip()
        perfil.bio            = request.POST.get('bio', '').strip()
        perfil.notif_email    = 'notif_email'    in request.POST
        perfil.notif_sms      = 'notif_sms'      in request.POST
        perfil.notif_whatsapp = 'notif_whatsapp' in request.POST

        if 'foto' in request.FILES:
            # Eliminar foto anterior si existe
            if perfil.foto:
                try:
                    perfil.foto.delete(save=False)
                except Exception:
                    pass
            perfil.foto = request.FILES['foto']

        perfil.save()

        messages.success(request, 'Perfil actualizado correctamente.')
        return redirect('mi_perfil')

    return render(request, 'core/admin/perfil.html', {
        'perfil': perfil,
        'colaborador': colaborador,
    })


# ─── Backup ─────────────────────────────────────────────────────────────────

@super_admin_required
def backup_manual(request):
    """Ejecuta un backup manual de la base de datos."""
    try:
        from django.conf import settings
        db = settings.DATABASES['default']

        backup_dir = os.path.join(settings.BASE_DIR, 'backups')
        os.makedirs(backup_dir, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = os.path.join(backup_dir, f'sigma_backup_{timestamp}.sql')

        env = os.environ.copy()
        env['PGPASSWORD'] = db.get('PASSWORD', '')

        result = subprocess.run([
            'pg_dump',
            '-h', db.get('HOST', 'localhost'),
            '-p', str(db.get('PORT', '5432')),
            '-U', db.get('USER', 'postgres'),
            '-d', db.get('NAME', ''),
            '-f', filename,
            '--no-password',
        ], env=env, capture_output=True, text=True, timeout=120)

        if result.returncode == 0:
            size_kb = os.path.getsize(filename) // 1024
            messages.success(
                request,
                f'Backup creado: sigma_backup_{timestamp}.sql ({size_kb} KB)'
            )
            log_auditoria(request, 'backup', 'sistema', f'Backup manual: sigma_backup_{timestamp}.sql')
            logger.info('Backup manual creado: %s por %s', filename, request.user)
        else:
            messages.error(request, f'Error al crear backup: {result.stderr[:200]}')
            logger.error('Error backup: %s', result.stderr)

    except FileNotFoundError:
        messages.error(request, 'pg_dump no encontrado. Asegúrate de tener PostgreSQL instalado en el PATH.')
    except Exception as e:
        messages.error(request, f'Error inesperado: {e}')
        logger.exception('Error en backup_manual')

    return redirect('admin_dashboard')
