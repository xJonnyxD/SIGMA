"""
Migration 0009 — Elimina columna huérfana 'fecha_registro' de core_colaborador.

Esta columna quedó en la base de datos de una versión anterior del modelo
pero nunca se creó una migración para eliminarla. Su ausencia en el modelo
actual provoca IntegrityError al crear Colaboradores desde el panel de admin.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_comunicados_auditoria'),
    ]

    operations = [
        migrations.RunSQL(
            sql='ALTER TABLE core_colaborador DROP COLUMN IF EXISTS fecha_registro;',
            reverse_sql=(
                'ALTER TABLE core_colaborador '
                'ADD COLUMN fecha_registro TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW();'
            ),
        ),
    ]
