# -*- coding: utf-8 -*-
"""
Crea usuarios de demostración para pruebas rápidas.
Uso: python manage.py crear_usuarios_demo
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from core.models import Colaborador, UnidadOrganizativa


class Command(BaseCommand):
    help = 'Crea usuarios de demostración (admin_demo y colaborador_demo)'

    def handle(self, *args, **options):
        # ── Admin demo ────────────────────────────────────────
        admin_user, created = User.objects.update_or_create(
            username='admin_demo',
            defaults={
                'first_name': 'Admin',
                'last_name': 'Demo',
                'email': 'admin.demo@alcaldia.gob.sv',
                'is_superuser': True,
                'is_staff': True,
                'is_active': True,
            }
        )
        admin_user.set_password('demo1234')
        admin_user.save()

        accion = 'creado' if created else 'actualizado'
        self.stdout.write(self.style.SUCCESS(
            f'  Usuario admin_demo {accion} (superusuario)'
        ))

        # ── Colaborador demo ──────────────────────────────────
        colab_user, created = User.objects.update_or_create(
            username='colaborador_demo',
            defaults={
                'first_name': 'Colaborador',
                'last_name': 'Demo',
                'email': 'colaborador.demo@alcaldia.gob.sv',
                'is_superuser': False,
                'is_staff': False,
                'is_active': True,
            }
        )
        colab_user.set_password('demo1234')
        colab_user.save()

        # Asignar a la primera unidad organizativa activa
        unidad = UnidadOrganizativa.activos.first()
        if unidad:
            Colaborador.objects.update_or_create(
                usuario=colab_user,
                defaults={
                    'unidad': unidad,
                    'cargo': 'Colaborador de prueba',
                }
            )
            self.stdout.write(self.style.SUCCESS(
                f'  Usuario colaborador_demo {accion} (unidad: {unidad.nombre})'
            ))
        else:
            self.stdout.write(self.style.WARNING(
                '  colaborador_demo creado pero sin unidad asignada.'
                ' Ejecuta primero: python manage.py cargar_estructura'
            ))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('Cuentas de demostración listas:'))
        self.stdout.write(f'  admin_demo       / demo1234  (Super Admin)')
        self.stdout.write(f'  colaborador_demo / demo1234  (Colaborador)')
        self.stdout.write('')
