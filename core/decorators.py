# core/decorators.py
from django.shortcuts import redirect
from django.contrib import messages
from django.conf import settings
from functools import wraps


def _redirect_login(request):
    """Redirige al login preservando la URL de destino."""
    return redirect(f'{settings.LOGIN_URL}?next={request.path}')


def admin_required(view_func):
    """Decorador para vistas que pueden ver admins y super admins"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _redirect_login(request)

        if request.user.is_superuser or request.user.is_staff:
            return view_func(request, *args, **kwargs)

        messages.error(request, '⛔ No tienes permiso para acceder a esta página (requiere nivel Admin)')
        return redirect('home')
    return _wrapped_view


def super_admin_required(view_func):
    """Decorador para vistas que solo puede ver el Super Admin"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _redirect_login(request)

        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        messages.error(request, '⛔ Solo el Super Admin puede acceder a esta página')
        return redirect('home')
    return _wrapped_view


def colaborador_required(view_func):
    """Decorador para vistas que requieren ser colaborador"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _redirect_login(request)

        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        if hasattr(request.user, 'colaborador'):
            return view_func(request, *args, **kwargs)

        messages.error(request, '⛔ Esta página es solo para colaboradores')
        return redirect('home')
    return _wrapped_view


def misma_unidad_required(view_func):
    """Decorador para asegurar que el colaborador solo vea su unidad."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _redirect_login(request)

        if request.user.is_superuser or request.user.is_staff:
            return view_func(request, *args, **kwargs)

        if not hasattr(request.user, 'colaborador'):
            messages.error(request, '⛔ No tienes permiso para acceder')
            return redirect('home')

        unidad_id = kwargs.get('unidad_id')
        colaborador_unidad = getattr(request.user.colaborador, 'unidad', None)

        # Si la vista requiere unidad_id, validarla siempre
        if unidad_id is not None:
            if colaborador_unidad is None or colaborador_unidad.id != unidad_id:
                messages.error(request, '⛔ Solo puedes ver información de tu propia unidad')
                return redirect('mis_entregas')
        elif colaborador_unidad is None:
            # Colaborador sin unidad asignada no puede acceder
            messages.error(request, '⛔ Tu cuenta no tiene una unidad asignada')
            return redirect('home')

        return view_func(request, *args, **kwargs)
    return _wrapped_view


def solo_colaboradores(view_func):
    """Decorador para vistas que SOLO colaboradores pueden ver"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _redirect_login(request)

        if request.user.is_superuser:
            messages.error(request, '⛔ Esta vista es exclusiva para colaboradores')
            return redirect('visor_maestro')

        if hasattr(request.user, 'colaborador'):
            return view_func(request, *args, **kwargs)

        messages.error(request, '⛔ Esta página es solo para colaboradores')
        return redirect('home')
    return _wrapped_view