"""
SIGMA v2 — Migración: nuevos campos y modelos

Agrega:
  - RegistroAuditoria.hash_cadena, hash_anterior  (hash chain SHA-256)
  - Entrega.archivo_hash, verificacion_token       (firma digital QR)
  - Modelo EntidadFederada                          (federación M2M)
  - Modelo AcuerdoFederacion
  - Modelo EventoFederado
  - Modelo PrediccionCumplimiento                  (semáforo de riesgo)
"""

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_drive_documentos'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [

        # ── RegistroAuditoria: campos hash chain ──────────────────────────
        migrations.AddField(
            model_name='registroauditoria',
            name='hash_cadena',
            field=models.CharField(
                blank=True, db_index=True, default='', editable=False, max_length=64
            ),
        ),
        migrations.AddField(
            model_name='registroauditoria',
            name='hash_anterior',
            field=models.CharField(
                blank=True, default='', editable=False, max_length=64
            ),
        ),

        # ── Entrega: firma digital QR ─────────────────────────────────────
        migrations.AddField(
            model_name='entrega',
            name='archivo_hash',
            field=models.CharField(
                blank=True, default='', editable=False, max_length=64
            ),
        ),
        migrations.AddField(
            model_name='entrega',
            name='verificacion_token',
            field=models.CharField(
                blank=True, db_index=True, default='', editable=False, max_length=128
            ),
        ),

        # ── EntidadFederada ───────────────────────────────────────────────
        migrations.CreateModel(
            name='EntidadFederada',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('nombre', models.CharField(max_length=200, verbose_name='Nombre de la entidad')),
                ('descripcion', models.TextField(blank=True, default='', verbose_name='Descripción')),
                ('url_base', models.URLField(max_length=300, verbose_name='URL base de la instancia SIGMA')),
                ('api_key_hash', models.CharField(blank=True, default='', editable=False, max_length=128, verbose_name='Hash de la API Key')),
                ('estado', models.CharField(
                    choices=[('activo', 'Activo'), ('pausado', 'Pausado'), ('revocado', 'Revocado')],
                    db_index=True, default='activo', max_length=20
                )),
                ('ultimo_sync', models.DateTimeField(blank=True, null=True, verbose_name='Último sincronización')),
                ('configurado_por', models.ForeignKey(
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='entidades_federadas',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name': 'Entidad Federada',
                'verbose_name_plural': 'Entidades Federadas',
                'ordering': ['nombre'],
            },
        ),

        # ── AcuerdoFederacion ─────────────────────────────────────────────
        migrations.CreateModel(
            name='AcuerdoFederacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('tipo_datos', models.CharField(
                    choices=[
                        ('entregas_publicas', 'Entregas públicas'),
                        ('estructura', 'Estructura organizativa'),
                        ('estadisticas', 'Estadísticas agregadas'),
                    ],
                    max_length=30,
                )),
                ('direccion', models.CharField(
                    choices=[
                        ('enviar', 'Enviar datos a la entidad'),
                        ('recibir', 'Recibir datos de la entidad'),
                        ('bidireccional', 'Bidireccional'),
                    ],
                    default='bidireccional', max_length=20,
                )),
                ('activo', models.BooleanField(default=True)),
                ('notas', models.TextField(blank=True, default='')),
                ('entidad', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='acuerdos',
                    to='core.entidadfederada',
                )),
            ],
            options={
                'verbose_name': 'Acuerdo de Federación',
                'verbose_name_plural': 'Acuerdos de Federación',
                'unique_together': {('entidad', 'tipo_datos', 'direccion')},
            },
        ),

        # ── EventoFederado ────────────────────────────────────────────────
        migrations.CreateModel(
            name='EventoFederado',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('tipo', models.CharField(
                    choices=[
                        ('entrega.nueva', 'Nueva entrega publicada'),
                        ('estructura.actualizada', 'Estructura actualizada'),
                        ('solicitud.webhook', 'Webhook entrante'),
                    ],
                    db_index=True, max_length=40,
                )),
                ('payload', models.JSONField(default=dict)),
                ('procesado', models.BooleanField(db_index=True, default=False)),
                ('error', models.TextField(blank=True, default='')),
                ('recibido_en', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('entidad', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='eventos',
                    to='core.entidadfederada',
                )),
            ],
            options={
                'verbose_name': 'Evento Federado',
                'verbose_name_plural': 'Eventos Federados',
                'ordering': ['-recibido_en'],
            },
        ),

        # ── PrediccionCumplimiento ────────────────────────────────────────
        migrations.CreateModel(
            name='PrediccionCumplimiento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('porcentaje', models.FloatField(default=0.0, verbose_name='% cumplimiento histórico')),
                ('nivel', models.CharField(
                    choices=[
                        ('verde', 'Verde — Bajo riesgo'),
                        ('amarillo', 'Amarillo — Riesgo moderado'),
                        ('rojo', 'Rojo — Riesgo alto'),
                    ],
                    db_index=True, default='amarillo', max_length=10,
                )),
                ('entregas_total', models.PositiveIntegerField(default=0)),
                ('entregas_tiempo', models.PositiveIntegerField(default=0, verbose_name='Entregas a tiempo')),
                ('calculado_en', models.DateTimeField(auto_now=True)),
                ('unidad', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='prediccion_cumplimiento',
                    to='core.unidadorganizativa',
                )),
            ],
            options={
                'verbose_name': 'Predicción de Cumplimiento',
                'verbose_name_plural': 'Predicciones de Cumplimiento',
                'ordering': ['nivel', 'porcentaje'],
            },
        ),
    ]
