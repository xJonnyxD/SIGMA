# test_django.py
import os
import sys

print("1. Configurando DJANGO_SETTINGS_MODULE...")
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
print("2. Importando django...")
import django
print("3. Ejecutando django.setup()...")
django.setup()
print("4. Importando modelos...")
from core.models import UnidadOrganizativa
print("5. Contando unidades existentes...")
total = UnidadOrganizativa.objects.count()
print(f"6. ÉXITO! Hay {total} unidades en la base de datos.")