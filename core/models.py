"""
SIGMA - Sistema Integrado de Gestión Municipal y Archivo
models.py v2 — Optimizado y corregido

Cambios principales vs. v1:
  - Eliminada recursión peligrosa en _actualizar_cache_descendientes
  - ValidationError en lugar de ValueError
  - Protección contra None en ruta_archivo_entrega
  - Manager separado para queries con/sin select_related
  - Señales para mantener contadores sincronizados
  - Logging profesional en lugar de print()
  - Soft-delete manager automático
  - Validaciones seguras para edición de registros existentes
"""

import os
import logging
from datetime import timedelta

from django.db import models
from django.db.models import Q, Count, F
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.utils import timezone

logger = logging.getLogger(__name__)


# ============================================================
# BASE
# ============================================================

class BaseModel(models.Model):
    """Modelo base con timestamps de auditoría."""

    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ActivoManager(models.Manager):
    """Manager que filtra solo registros activos por defecto."""

    def get_queryset(self):
        return super().get_queryset().filter(activo=True)


# ============================================================
# ESTRUCTURA ORGANIZACIONAL
# ============================================================

class UnidadOrganizativa(BaseModel):
    """
    Cualquier unidad del organigrama municipal.

    Usa un campo 'nivel' cacheado para evitar traversals recursivos.
    La actualización de descendientes se hace con un solo UPDATE en bulk.
    """

    TIPO_UNIDAD = [
        ('concejo', 'Concejo Municipal'),
        ('alcalde', 'Alcaldía'),
        ('sindicatura', 'Sindicatura'),
        ('secretaria', 'Secretaría Municipal'),
        ('direccion', 'Dirección'),
        ('subdireccion', 'Subdirección'),
        ('gerencia', 'Gerencia'),
        ('subgerencia', 'Subgerencia'),
        ('departamento', 'Departamento'),
        ('unidad', 'Unidad'),
        ('instituto', 'Instituto / Entidad Descentralizada'),
        ('comite', 'Comité'),
        ('otro', 'Otro'),
    ]

    nombre = models.CharField(max_length=200, db_index=True)
    codigo = models.CharField(
        'Código', max_length=30, blank=True, default='', db_index=True,
        help_text='Código oficial de la unidad (ej: GM-001)',
    )
    tipo = models.CharField(
        max_length=30, choices=TIPO_UNIDAD, default='unidad', db_index=True,
    )
    padre = models.ForeignKey(
        'self',
        on_delete=models.PROTECT,  # ← PROTECT, no CASCADE: evita borrar áreas con hijas
        null=True, blank=True,
        related_name='hijas',
        db_index=True,
    )
    nivel = models.PositiveIntegerField(default=0, editable=False, db_index=True)
    descripcion = models.TextField(blank=True, default='')
    responsable = models.ForeignKey(
        'Colaborador',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='unidades_a_cargo',
        verbose_name='Responsable / Jefe',
    )
    activo = models.BooleanField(default=True, db_index=True)

    # Contadores (se actualizan vía señales, no manualmente)
    total_colaboradores = models.PositiveIntegerField(default=0, editable=False)
    total_entregas = models.PositiveIntegerField(default=0, editable=False)

    # Managers
    objects = models.Manager()  # default: todos los registros
    activos = ActivoManager()   # solo activos

    class Meta:
        verbose_name = 'Unidad Organizativa'
        verbose_name_plural = 'Unidades Organizativas'
        ordering = ['nivel', 'tipo', 'nombre']
        indexes = [
            models.Index(fields=['nivel', 'activo']),
            models.Index(fields=['padre', 'activo']),
            models.Index(fields=['tipo', 'activo']),
        ]

    def __str__(self):
        return f'{self.nombre} ({self.get_tipo_display()})'

    def clean(self):
        if self.padre_id and self.pk:
            if self.padre_id == self.pk:
                raise ValidationError('Una unidad no puede ser su propio padre.')
            if self._es_descendiente(self.padre_id):
                raise ValidationError(
                    'No se puede asignar como padre una unidad descendiente.'
                )

    def save(self, *args, **kwargs):
        self.full_clean()  # ejecuta clean() + validadores de campo
        self.nivel = self._calcular_nivel()
        super().save(*args, **kwargs)
        self._actualizar_niveles_hijas()

    # -- helpers internos --

    def _calcular_nivel(self):
        """Calcula el nivel caminando hacia la raíz (máx ~6 niveles)."""
        nivel = 0
        nodo = self.padre
        while nodo is not None:
            nivel += 1
            nodo = nodo.padre
            if nivel > 20:  # protección contra ciclos
                raise ValidationError('Se detectó un ciclo en la jerarquía.')
        return nivel

    def _es_descendiente(self, unidad_id):
        """Verifica si unidad_id es descendiente de self (evita ciclos)."""
        ids_hijas = set(
            UnidadOrganizativa.objects.filter(padre_id=self.pk)
            .values_list('id', flat=True)
        )
        visitados = set()
        while ids_hijas:
            if unidad_id in ids_hijas:
                return True
            visitados |= ids_hijas
            ids_hijas = set(
                UnidadOrganizativa.objects.filter(padre_id__in=ids_hijas)
                .exclude(id__in=visitados)
                .values_list('id', flat=True)
            )
        return False

    def _actualizar_niveles_hijas(self):
        """
        Actualiza niveles de hijas directas con un solo UPDATE.
        Django signals propagan hacia abajo si es necesario.
        """
        hijas = UnidadOrganizativa.objects.filter(padre=self)
        nivel_esperado = self.nivel + 1
        hijas_desactualizadas = hijas.exclude(nivel=nivel_esperado)
        if hijas_desactualizadas.exists():
            hijas_desactualizadas.update(nivel=nivel_esperado)
            # propagar un nivel más abajo
            for hija in hijas_desactualizadas:
                hija._actualizar_niveles_hijas()

    def get_ruta_completa(self):
        """Jerarquía completa como string: 'Alcaldía > Dir. General > TI'"""
        partes = []
        nodo = self
        while nodo:
            partes.append(nodo.nombre)
            nodo = nodo.padre
        return ' > '.join(reversed(partes))

    def get_descendientes_ids(self):
        """
        Retorna IDs de todos los descendientes (BFS, sin recursión Python).
        Útil para queries: Entrega.objects.filter(unidad_id__in=ids)
        """
        todos = []
        pendientes = list(
            self.hijas.values_list('id', flat=True)
        )
        while pendientes:
            todos.extend(pendientes)
            pendientes = list(
                UnidadOrganizativa.objects
                .filter(padre_id__in=pendientes)
                .values_list('id', flat=True)
            )
        return todos


# ============================================================
# PERSONAS
# ============================================================

class Colaborador(BaseModel):
    """Trabajador interno de la alcaldía."""

    usuario = models.OneToOneField(
        User, on_delete=models.CASCADE,
        related_name='colaborador', primary_key=True,
    )
    unidad = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='colaboradores', db_index=True,
    )
    foto = models.ImageField(
        upload_to='colaboradores/fotos/', null=True, blank=True,
        verbose_name='Foto de perfil',
    )
    cargo = models.CharField(max_length=200, db_index=True)
    telefono_personal = models.CharField(max_length=20, blank=True, default='')
    telefono_oficina = models.CharField(max_length=20, blank=True, default='')
    proyectos = models.TextField(blank=True, default='')
    presupuesto_asignado = models.DecimalField(
        max_digits=15, decimal_places=2,
        blank=True, null=True,
        validators=[MinValueValidator(0)],
    )
    funciones = models.TextField(blank=True, default='')
    observaciones_internas = models.TextField(blank=True, default='')
    activo = models.BooleanField(default=True, db_index=True)

    objects = models.Manager()
    activos = ActivoManager()

    class Meta:
        verbose_name = 'Colaborador'
        verbose_name_plural = 'Colaboradores'
        ordering = ['unidad', 'cargo']
        indexes = [
            models.Index(fields=['unidad', 'activo']),
            models.Index(fields=['cargo', 'activo']),
        ]

    def __str__(self):
        nombre = self.usuario.get_full_name() or self.usuario.username
        return f'{nombre} — {self.cargo}'


class PerfilUsuario(BaseModel):
    """
    Perfil público de cualquier usuario del sistema.
    Se crea automáticamente vía señal al crear el User.
    """

    usuario = models.OneToOneField(
        User, on_delete=models.CASCADE,
        related_name='perfil', primary_key=True,
    )
    foto = models.ImageField(
        upload_to='perfiles/', null=True, blank=True,
        verbose_name='Foto de perfil',
    )
    telefono = models.CharField(
        'Teléfono / WhatsApp', max_length=20, blank=True, default='',
        help_text='Incluye código de país. Ej: +50312345678',
    )
    bio = models.TextField(
        'Sobre mí', blank=True, default='',
        help_text='Breve descripción personal o profesional.',
    )

    # ── Preferencias de notificación ────────────────────────────────────
    notif_email = models.BooleanField(
        'Notificaciones por correo', default=True,
        help_text='Recibir recordatorios y avisos por email.',
    )
    notif_sms = models.BooleanField(
        'Notificaciones por SMS', default=False,
        help_text='Requiere número de teléfono y configuración Twilio.',
    )
    notif_whatsapp = models.BooleanField(
        'Notificaciones por WhatsApp', default=False,
        help_text='Requiere número de WhatsApp y Twilio WhatsApp.',
    )

    class Meta:
        verbose_name = 'Perfil de usuario'
        verbose_name_plural = 'Perfiles de usuario'

    def __str__(self):
        return f'Perfil de {self.usuario.get_full_name() or self.usuario.username}'

    def foto_url(self):
        """Devuelve la URL de la foto o None."""
        if self.foto:
            return self.foto.url
        return None


# ============================================================
# ENTREGAS
# ============================================================

EXTENSIONES_PERMITIDAS = [
    'pdf', 'doc', 'docx', 'xls', 'xlsx',
    'ppt', 'pptx', 'txt', 'csv', 'zip',
]


def ruta_archivo_entrega(instance, filename):
    """Genera ruta organizada: entregas/<unidad_id>/<año>/<timestamp>.<ext>"""
    ext = os.path.splitext(filename)[1].lower()
    unidad_id = instance.unidad_id or 'sin-unidad'
    anio = instance.fecha_inicio.year if instance.fecha_inicio else 'sin-fecha'
    nombre = f'{timezone.now().strftime("%Y%m%d_%H%M%S")}{ext}'
    return f'entregas/{unidad_id}/{anio}/{nombre}'


class EntregaQuerySet(models.QuerySet):
    """QuerySet encadenable para Entrega."""

    def con_relaciones(self):
        """Usa select_related solo cuando lo necesitas explícitamente."""
        return self.select_related(
            'unidad', 'colaborador_responsable',
            'creado_por', 'ultima_modificacion_por',
        )

    def publicas(self):
        return self.filter(visibilidad='publico')

    def privadas(self):
        return self.filter(visibilidad='privado')

    def por_unidad(self, unidad):
        return self.filter(unidad=unidad)

    def por_periodo(self, fecha_inicio, fecha_fin):
        return self.filter(
            fecha_inicio__gte=fecha_inicio,
            fecha_fin__lte=fecha_fin,
        )

    def por_periodicidad(self, periodicidad):
        return self.filter(periodicidad=periodicidad)

    def recientes(self, dias=30):
        desde = timezone.now() - timedelta(days=dias)
        return self.filter(fecha_creacion__gte=desde)


class EntregaManager(models.Manager):
    """Manager que expone el QuerySet personalizado."""

    def get_queryset(self):
        return EntregaQuerySet(self.model, using=self._db)

    def con_relaciones(self):
        return self.get_queryset().con_relaciones()

    def publicas(self):
        return self.get_queryset().publicas()

    def privadas(self):
        return self.get_queryset().privadas()

    def recientes(self, dias=30):
        return self.get_queryset().recientes(dias)


class Entrega(BaseModel):
    """Informe o reporte que las unidades entregan periódicamente."""

    TIPO_PERIODICIDAD = [
        ('mensual', 'Mensual'),
        ('trimestral', 'Trimestral'),
        ('semestral', 'Semestral'),
        ('anual', 'Anual'),
        ('puntual', 'Solicitud Puntual'),
    ]

    VISIBILIDAD = [
        ('publico', 'Público (visible para ciudadanos)'),
        ('privado', 'Privado (solo interno)'),
    ]

    # -- relaciones --
    unidad = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.CASCADE,
        related_name='entregas', db_index=True,
    )
    colaborador_responsable = models.ForeignKey(
        Colaborador, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='entregas_responsable',
    )

    # -- datos del informe --
    nombre_informe = models.CharField(max_length=300, db_index=True)
    descripcion = models.TextField(blank=True, default='')
    fecha_inicio = models.DateField(db_index=True)
    fecha_fin = models.DateField(db_index=True)
    periodicidad = models.CharField(
        max_length=20, choices=TIPO_PERIODICIDAD,
        default='mensual', db_index=True,
    )

    # -- archivo --
    archivo_adjunto = models.FileField(
        upload_to=ruta_archivo_entrega,
        blank=True, null=True,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_PERMITIDAS)],
    )
    nombre_archivo_original = models.CharField(
        max_length=500, blank=True, default='', editable=False,
    )
    tamano_archivo = models.BigIntegerField(
        blank=True, null=True, editable=False,
    )
    tipo_archivo = models.CharField(
        max_length=50, blank=True, default='', editable=False,
    )

    # -- metadata --
    observaciones = models.TextField(blank=True, default='')
    visibilidad = models.CharField(
        max_length=10, choices=VISIBILIDAD,
        default='privado', db_index=True,
    )

    # -- auditoría --
    creado_por = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='entregas_creadas', editable=False,
    )
    ultima_modificacion_por = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='entregas_modificadas', editable=False,
    )

    # -- firma digital (SIGMA v2) ──────────────────────────────────────────
    # Hash SHA-256 del archivo adjunto — permite verificar integridad
    archivo_hash = models.CharField(max_length=64, blank=True, default='', editable=False)
    # Token HMAC para el QR de verificación pública
    verificacion_token = models.CharField(max_length=128, blank=True, default='', editable=False, db_index=True)

    # -- manager --
    objects = EntregaManager()

    class Meta:
        verbose_name = 'Entrega'
        verbose_name_plural = 'Entregas'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['unidad', '-fecha_creacion']),
            models.Index(fields=['periodicidad', '-fecha_creacion']),
            models.Index(fields=['visibilidad', '-fecha_creacion']),
            models.Index(fields=['fecha_inicio', 'fecha_fin']),
        ]

    def __str__(self):
        return f'{self.nombre_informe} — {self.unidad.nombre}'

    def clean(self):
        if self.fecha_inicio and self.fecha_fin:
            if self.fecha_fin < self.fecha_inicio:
                raise ValidationError({
                    'fecha_fin': 'La fecha fin no puede ser anterior a la fecha de inicio.',
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        self._procesar_archivo()
        super().save(*args, **kwargs)

    def _procesar_archivo(self):
        """Extrae metadatos del archivo adjunto."""
        if not self.archivo_adjunto:
            return
        try:
            if not self.nombre_archivo_original:
                self.nombre_archivo_original = os.path.basename(
                    self.archivo_adjunto.name
                )
            self.tamano_archivo = self.archivo_adjunto.size
            self.tipo_archivo = os.path.splitext(
                self.archivo_adjunto.name
            )[1].lower().lstrip('.')
        except Exception:
            logger.exception('Error procesando archivo de entrega %s', self.pk)

    def get_tamano_formateado(self):
        """Retorna tamaño en formato legible: '2.45 MB'"""
        if not self.tamano_archivo:
            return 'Sin archivo'
        size = float(self.tamano_archivo)
        for unidad in ('B', 'KB', 'MB', 'GB'):
            if size < 1024:
                return f'{size:.1f} {unidad}'
            size /= 1024
        return f'{size:.1f} TB'

    def es_publica(self):
        return self.visibilidad == 'publico'


# ============================================================
# HISTORIAL DE ENTREGAS
# ============================================================

class HistorialEntrega(BaseModel):
    """Registro de cada cambio realizado sobre una entrega."""

    TIPO_ACCION = [
        ('creacion', 'Creación'),
        ('edicion', 'Edición'),
        ('archivo', 'Cambio de archivo'),
        ('visibilidad', 'Cambio de visibilidad'),
        ('eliminacion', 'Eliminación'),
    ]

    entrega = models.ForeignKey(
        Entrega, on_delete=models.CASCADE,
        related_name='historial', db_index=True,
    )
    usuario = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='cambios_entregas', db_index=True,
    )
    accion = models.CharField(max_length=20, choices=TIPO_ACCION, db_index=True)
    descripcion = models.TextField()
    campos_modificados = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default='')

    class Meta:
        verbose_name = 'Historial de Entrega'
        verbose_name_plural = 'Historial de Entregas'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['entrega', '-fecha_creacion']),
            models.Index(fields=['usuario', '-fecha_creacion']),
            models.Index(fields=['accion', '-fecha_creacion']),
        ]

    def __str__(self):
        fecha = self.fecha_creacion.strftime('%d/%m/%Y %H:%M')
        return f'{self.get_accion_display()} — {self.entrega.nombre_informe} — {fecha}'

    def get_cambios_formateados(self):
        """Retorna lista de dicts: [{'campo': ..., 'antes': ..., 'despues': ...}]"""
        if not self.campos_modificados:
            return []
        return [
            {
                'campo': campo,
                'antes': vals.get('antes', '—'),
                'despues': vals.get('despues', '—'),
            }
            for campo, vals in self.campos_modificados.items()
        ]


# ============================================================
# SOLICITUDES PUNTUALES
# ============================================================

class SolicitudPuntual(BaseModel):
    """Solicitud de información fuera del ciclo periódico."""

    titulo = models.CharField(max_length=300, db_index=True)
    descripcion = models.TextField()
    dirigido_a_todas = models.BooleanField(default=True, db_index=True)
    unidades_especificas = models.ManyToManyField(
        UnidadOrganizativa, blank=True,
        related_name='solicitudes_puntuales',
    )
    fecha_limite = models.DateField(db_index=True)
    creada_por = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='solicitudes_creadas',
    )
    activa = models.BooleanField(default=True, db_index=True)

    class Meta:
        verbose_name = 'Solicitud Puntual'
        verbose_name_plural = 'Solicitudes Puntuales'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['fecha_limite', 'activa']),
            models.Index(fields=['creada_por', '-fecha_creacion']),
        ]

    def __str__(self):
        return self.titulo

    def clean(self):
        # Solo validar fecha futura al CREAR, no al editar
        if not self.pk and self.fecha_limite:
            if self.fecha_limite < timezone.now().date():
                raise ValidationError({
                    'fecha_limite': 'La fecha límite debe ser posterior a hoy.',
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def get_unidades_destinatarias(self):
        if self.dirigido_a_todas:
            return UnidadOrganizativa.activos.all()
        return self.unidades_especificas.filter(activo=True)

    def get_progreso(self):
        """Retorna dict con total, respondidas y porcentaje."""
        total = self.get_unidades_destinatarias().count()
        respondidas = self.respuestas.count()
        porcentaje = round((respondidas / total) * 100, 1) if total else 0
        return {
            'total': total,
            'respondidas': respondidas,
            'porcentaje': porcentaje,
        }

    @property
    def esta_vencida(self):
        return self.activa and self.fecha_limite < timezone.now().date()


class RespuestaSolicitudPuntual(BaseModel):
    """Respuesta de una unidad a una solicitud puntual."""

    solicitud = models.ForeignKey(
        SolicitudPuntual, on_delete=models.CASCADE,
        related_name='respuestas', db_index=True,
    )
    unidad = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.CASCADE, db_index=True,
    )
    colaborador_responsable = models.ForeignKey(
        Colaborador, on_delete=models.SET_NULL,
        null=True, blank=True,
    )
    nombre_informe = models.CharField(max_length=300)
    archivo_adjunto = models.FileField(
        upload_to='solicitudes_puntuales/',
        blank=True, null=True,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_PERMITIDAS)],
    )
    observaciones = models.TextField(blank=True, default='')
    fecha_entrega = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = 'Respuesta a Solicitud'
        verbose_name_plural = 'Respuestas a Solicitudes'
        constraints = [
            models.UniqueConstraint(
                fields=['solicitud', 'unidad'],
                name='respuesta_unica_por_unidad',
            ),
        ]
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['solicitud', 'unidad']),
            models.Index(fields=['unidad', '-fecha_creacion']),
        ]

    def __str__(self):
        return f'{self.unidad.nombre} → {self.solicitud.titulo}'

    @property
    def fue_a_tiempo(self):
        return self.fecha_creacion.date() <= self.solicitud.fecha_limite


# ============================================================
# VACIADO DE INFORMACIÓN
# ============================================================

class PlantillaVaciado(BaseModel):
    """
    Formulario/plantilla creado por el encargado para recopilar información
    estructurada de las unidades. Similar a un formulario tipo Google Forms,
    pero interno y controlado por el administrador.
    """

    titulo = models.CharField('Título', max_length=300, db_index=True)
    descripcion = models.TextField('Descripción', blank=True, default='')
    instrucciones = models.TextField(
        'Instrucciones para el colaborador', blank=True, default='',
    )
    creado_por = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='plantillas_vaciado',
    )
    activo = models.BooleanField(default=True, db_index=True)
    fecha_limite = models.DateField('Fecha límite', null=True, blank=True, db_index=True)
    dirigido_a_todas = models.BooleanField(
        'Dirigido a todas las unidades', default=True, db_index=True,
    )
    unidades_especificas = models.ManyToManyField(
        UnidadOrganizativa, blank=True,
        related_name='plantillas_vaciado',
        verbose_name='Unidades específicas',
    )
    permite_borrador = models.BooleanField(
        'Permite guardar como borrador', default=True,
    )

    class Meta:
        verbose_name = 'Plantilla de Vaciado'
        verbose_name_plural = 'Plantillas de Vaciado'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['activo', '-fecha_creacion']),
            models.Index(fields=['fecha_limite', 'activo']),
        ]

    def __str__(self):
        return self.titulo

    def get_unidades_destinatarias(self):
        """Retorna QS de unidades a las que aplica esta plantilla."""
        if self.dirigido_a_todas:
            return UnidadOrganizativa.activos.all()
        return self.unidades_especificas.filter(activo=True)

    def get_progreso(self):
        """Dict con total, enviadas y porcentaje de respuestas enviadas."""
        total = self.get_unidades_destinatarias().count()
        enviadas = self.respuestas.filter(estado='enviado').count()
        porcentaje = round((enviadas / total) * 100, 1) if total else 0
        return {'total': total, 'enviadas': enviadas, 'porcentaje': porcentaje}

    def clean(self):
        if not self.pk and self.fecha_limite:
            if self.fecha_limite < timezone.now().date():
                raise ValidationError({
                    'fecha_limite': 'La fecha límite debe ser posterior a hoy.',
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def esta_vencida(self):
        return self.activo and self.fecha_limite and self.fecha_limite < timezone.now().date()


class CampoVaciado(BaseModel):
    """Campo/pregunta dentro de una plantilla de vaciado."""

    TIPOS = [
        ('texto', 'Texto corto'),
        ('texto_largo', 'Texto largo'),
        ('numero', 'Número'),
        ('fecha', 'Fecha'),
        ('seleccion', 'Selección única'),
        ('seleccion_multiple', 'Selección múltiple'),
        ('si_no', 'Sí / No'),
        ('archivo', 'Archivo adjunto'),
    ]

    plantilla = models.ForeignKey(
        PlantillaVaciado, on_delete=models.CASCADE,
        related_name='campos', db_index=True,
    )
    etiqueta = models.CharField('Etiqueta / Pregunta', max_length=300)
    tipo = models.CharField(max_length=30, choices=TIPOS, db_index=True)
    requerido = models.BooleanField('Campo obligatorio', default=False)
    opciones = models.JSONField(
        default=list, blank=True,
        help_text='Lista de opciones (solo para tipo selección).',
    )
    texto_ayuda = models.CharField(
        'Texto de ayuda', max_length=500, blank=True, default='',
    )
    orden = models.PositiveIntegerField(default=0, db_index=True)

    class Meta:
        verbose_name = 'Campo de Vaciado'
        verbose_name_plural = 'Campos de Vaciado'
        ordering = ['orden']
        indexes = [
            models.Index(fields=['plantilla', 'orden']),
        ]

    def __str__(self):
        return f'{self.plantilla.titulo} — {self.etiqueta}'


class RespuestaVaciado(BaseModel):
    """Respuesta de una unidad a una plantilla de vaciado."""

    ESTADOS = [
        ('borrador', 'Borrador'),
        ('enviado', 'Enviado'),
    ]

    plantilla = models.ForeignKey(
        PlantillaVaciado, on_delete=models.CASCADE,
        related_name='respuestas', db_index=True,
    )
    unidad = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.CASCADE,
        related_name='respuestas_vaciado', db_index=True,
    )
    respondido_por = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, related_name='respuestas_vaciado',
    )
    estado = models.CharField(
        max_length=20, choices=ESTADOS, default='borrador', db_index=True,
    )
    fecha_envio = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Respuesta de Vaciado'
        verbose_name_plural = 'Respuestas de Vaciado'
        ordering = ['-fecha_creacion']
        constraints = [
            models.UniqueConstraint(
                fields=['plantilla', 'unidad'],
                name='respuesta_unica_vaciado_por_unidad',
            ),
        ]
        indexes = [
            models.Index(fields=['plantilla', 'estado']),
            models.Index(fields=['unidad', '-fecha_creacion']),
        ]

    def __str__(self):
        return f'{self.unidad.nombre} → {self.plantilla.titulo} [{self.get_estado_display()}]'

    def enviar(self):
        """Marca la respuesta como enviada."""
        self.estado = 'enviado'
        self.fecha_envio = timezone.now()
        self.save(update_fields=['estado', 'fecha_envio', 'fecha_actualizacion'])


class ValorCampoVaciado(BaseModel):
    """Valor ingresado para un campo específico dentro de una respuesta."""

    respuesta = models.ForeignKey(
        RespuestaVaciado, on_delete=models.CASCADE,
        related_name='valores', db_index=True,
    )
    campo = models.ForeignKey(
        CampoVaciado, on_delete=models.CASCADE,
        related_name='valores', db_index=True,
    )
    valor_texto = models.TextField(blank=True, default='')
    valor_archivo = models.FileField(
        upload_to='vaciados/',
        blank=True, null=True,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_PERMITIDAS)],
    )

    class Meta:
        verbose_name = 'Valor de Campo'
        verbose_name_plural = 'Valores de Campo'
        constraints = [
            models.UniqueConstraint(
                fields=['respuesta', 'campo'],
                name='valor_unico_por_campo_respuesta',
            ),
        ]
        indexes = [
            models.Index(fields=['respuesta', 'campo']),
        ]

    def __str__(self):
        return f'{self.campo.etiqueta}: {self.valor_texto[:50] or "(archivo)"}'


# ============================================================
# COMUNICADOS
# ============================================================

class Comunicado(BaseModel):
    """Aviso o circular publicado por el encargado para los colaboradores."""

    titulo = models.CharField('Título', max_length=300, db_index=True)
    contenido = models.TextField()
    archivo_adjunto = models.FileField(
        upload_to='comunicados/', null=True, blank=True,
        validators=[FileExtensionValidator(
            allowed_extensions=['pdf', 'doc', 'docx', 'xls', 'xlsx', 'jpg', 'png', 'zip']
        )],
    )
    creado_por = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name='comunicados_creados',
    )
    activo = models.BooleanField(default=True, db_index=True)
    fijado = models.BooleanField(
        'Fijar al inicio', default=False,
        help_text='Los comunicados fijados aparecen siempre en la parte superior.',
    )
    fecha_expiracion = models.DateField(null=True, blank=True, db_index=True)
    dirigido_a_todas = models.BooleanField(default=True)
    unidades_especificas = models.ManyToManyField(
        UnidadOrganizativa, blank=True, related_name='comunicados',
    )

    objects = models.Manager()
    activos = ActivoManager()

    class Meta:
        verbose_name = 'Comunicado'
        verbose_name_plural = 'Comunicados'
        ordering = ['-fijado', '-fecha_creacion']
        indexes = [
            models.Index(fields=['-fijado', '-fecha_creacion']),
        ]

    def __str__(self):
        return self.titulo

    def get_unidades_destinatarias(self):
        if self.dirigido_a_todas:
            return UnidadOrganizativa.activos.all()
        return self.unidades_especificas.filter(activo=True)

    def esta_vigente(self):
        from datetime import date
        if not self.activo:
            return False
        if self.fecha_expiracion and self.fecha_expiracion < date.today():
            return False
        return True


class LecturaComunicado(models.Model):
    """Registra qué usuario leyó cada comunicado."""

    comunicado = models.ForeignKey(
        Comunicado, on_delete=models.CASCADE, related_name='lecturas',
    )
    usuario = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='lecturas_comunicados',
    )
    fecha_lectura = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lectura de comunicado'
        constraints = [
            models.UniqueConstraint(
                fields=['comunicado', 'usuario'],
                name='lectura_unica_por_usuario',
            ),
        ]


# ============================================================
# AUDITORÍA GLOBAL
# ============================================================

class RegistroAuditoria(models.Model):
    """Log de acciones realizadas en el sistema."""

    ACCIONES = [
        ('login', 'Inicio de sesión'),
        ('logout', 'Cierre de sesión'),
        ('crear', 'Crear'),
        ('editar', 'Editar'),
        ('eliminar', 'Eliminar'),
        ('ver', 'Ver'),
        ('exportar', 'Exportar'),
        ('subir', 'Subir archivo'),
        ('enviar', 'Enviar'),
        ('backup', 'Backup'),
    ]

    MODULOS = [
        ('auth', 'Autenticación'),
        ('entregas', 'Entregas'),
        ('solicitudes', 'Solicitudes'),
        ('vaciados', 'Vaciados'),
        ('estructura', 'Estructura'),
        ('usuarios', 'Usuarios'),
        ('comunicados', 'Comunicados'),
        ('sistema', 'Sistema'),
    ]

    usuario = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='auditoria',
    )
    accion = models.CharField(max_length=20, choices=ACCIONES, db_index=True)
    modulo = models.CharField(max_length=30, choices=MODULOS, db_index=True)
    descripcion = models.TextField(blank=True, default='')
    ip = models.GenericIPAddressField(null=True, blank=True)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)

    # ── Hash chain (SIGMA v2) ──────────────────────────────────────────────
    # SHA-256 encadenado: permite detectar alteraciones retroactivas
    hash_cadena   = models.CharField(max_length=64, blank=True, default='', editable=False, db_index=True)
    hash_anterior = models.CharField(max_length=64, blank=True, default='', editable=False)

    class Meta:
        verbose_name = 'Registro de auditoría'
        verbose_name_plural = 'Registros de auditoría'
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['-fecha']),
            models.Index(fields=['usuario', '-fecha']),
            models.Index(fields=['modulo', 'accion']),
        ]

    def __str__(self):
        nombre = self.usuario.username if self.usuario else 'Anónimo'
        return f'{nombre} — {self.get_accion_display()} en {self.get_modulo_display()}'


# ============================================================
# CALENDARIO — EVENTOS MANUALES
# ============================================================

class EventoCalendario(BaseModel):
    """
    Evento manual del calendario: reuniones, tareas, recordatorios, etc.
    Los usuarios pueden crear eventos privados o compartidos con su unidad.
    """

    TIPO_EVENTO = [
        ('reunion',      '📅 Reunión'),
        ('tarea',        '✅ Tarea'),
        ('vencimiento',  '⏰ Vencimiento'),
        ('recordatorio', '🔔 Recordatorio'),
        ('feriado',      '🎉 Feriado / Festivo'),
        ('capacitacion', '📚 Capacitación'),
        ('otro',         '📌 Otro'),
    ]

    COLORES_TIPO = {
        'reunion':      '#3b82f6',
        'tarea':        '#8b5cf6',
        'vencimiento':  '#ef4444',
        'recordatorio': '#f59e0b',
        'feriado':      '#10b981',
        'capacitacion': '#06b6d4',
        'otro':         '#6b7280',
    }

    titulo      = models.CharField('Título', max_length=200)
    descripcion = models.TextField('Descripción', blank=True, default='')
    notas       = models.TextField('Notas / Observaciones', blank=True, default='')
    lugar       = models.CharField('Lugar', max_length=200, blank=True, default='')

    fecha_inicio = models.DateField('Fecha inicio', db_index=True)
    hora_inicio  = models.TimeField('Hora inicio', null=True, blank=True)
    fecha_fin    = models.DateField('Fecha fin', null=True, blank=True, db_index=True)
    hora_fin     = models.TimeField('Hora fin', null=True, blank=True)

    tipo  = models.CharField(max_length=20, choices=TIPO_EVENTO, default='reunion', db_index=True)
    color = models.CharField(max_length=7, default='#3b82f6')

    creado_por = models.ForeignKey(
        User, on_delete=models.CASCADE,
        related_name='eventos_calendario',
    )
    unidad = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='eventos_calendario',
        verbose_name='Unidad organizativa',
    )
    es_privado = models.BooleanField(
        'Privado', default=False,
        help_text='Solo visible para el creador',
    )

    # Recordatorio
    recordatorio_dias = models.PositiveSmallIntegerField(
        'Avisar (días antes)', default=0,
        help_text='0 = sin recordatorio por email',
    )
    recordatorio_hora  = models.TimeField('Hora del aviso', null=True, blank=True)
    recordatorio_email_enviado = models.BooleanField(default=False, editable=False)

    class Meta:
        verbose_name          = 'Evento de Calendario'
        verbose_name_plural   = 'Eventos de Calendario'
        ordering = ['fecha_inicio', 'hora_inicio']
        indexes = [
            models.Index(fields=['fecha_inicio']),
            models.Index(fields=['creado_por', 'fecha_inicio']),
            models.Index(fields=['tipo', 'fecha_inicio']),
        ]

    def __str__(self):
        return f'{self.titulo} ({self.fecha_inicio})'

    def save(self, *args, **kwargs):
        if not self.fecha_fin:
            self.fecha_fin = self.fecha_inicio
        # Asignar color según tipo solo al crear
        if not self.pk:
            self.color = self.COLORES_TIPO.get(self.tipo, '#6b7280')
        super().save(*args, **kwargs)

    @property
    def es_multidia(self):
        return self.fecha_fin and self.fecha_fin != self.fecha_inicio

    @property
    def hora_inicio_str(self):
        return self.hora_inicio.strftime('%H:%M') if self.hora_inicio else ''


# ============================================================
# DRIVE — Gestión de Documentos con Versiones
# ============================================================

def _drive_upload_path(instance, filename):
    """Genera ruta única para cada archivo del Drive."""
    import uuid
    from pathlib import Path
    ext = Path(filename).suffix.lower()
    return f'drive/{uuid.uuid4().hex}{ext}'


class CarpetaDrive(BaseModel):
    """
    Carpeta organizadora del Drive.
    Los documentos pueden pertenecer a una carpeta o estar en la raíz.
    """
    nombre      = models.CharField('Nombre', max_length=200)
    descripcion = models.TextField('Descripción', blank=True, default='')
    icono       = models.CharField('Ícono', max_length=10, default='📁')
    color       = models.CharField('Color', max_length=7, default='#3b82f6')
    creada_por  = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name='carpetas_drive',
    )

    class Meta:
        verbose_name        = 'Carpeta de Drive'
        verbose_name_plural = 'Carpetas de Drive'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    def total_documentos(self):
        return self.documentos.count()


class DocumentoDrive(BaseModel):
    """
    Documento con historial de versiones.
    Cada documento tiene 1..N versiones; la más reciente es la "actual".
    """
    titulo      = models.CharField('Título', max_length=300)
    descripcion = models.TextField('Descripción', blank=True, default='')
    carpeta     = models.ForeignKey(
        CarpetaDrive, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='documentos',
        verbose_name='Carpeta',
    )
    etiquetas   = models.CharField(
        'Etiquetas', max_length=500, blank=True, default='',
        help_text='Separadas por comas. Ej: presupuesto,2026,informe',
    )
    unidad      = models.ForeignKey(
        UnidadOrganizativa, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='documentos_drive',
        verbose_name='Unidad',
    )
    es_publico  = models.BooleanField(
        'Público', default=True,
        help_text='Si es público todos los usuarios pueden verlo.',
    )
    creado_por  = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name='documentos_drive',
    )

    class Meta:
        verbose_name        = 'Documento de Drive'
        verbose_name_plural = 'Documentos de Drive'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return self.titulo

    @property
    def version_actual(self):
        return self.versiones.order_by('-numero_version').first()

    @property
    def total_versiones(self):
        return self.versiones.count()

    def get_etiquetas_lista(self):
        return [e.strip() for e in self.etiquetas.split(',') if e.strip()]


class VersionDocumento(BaseModel):
    """
    Una versión específica de un DocumentoDrive.
    Cada vez que se sube un archivo nuevo o se restaura una versión,
    se crea un nuevo registro de VersionDocumento.
    """
    documento       = models.ForeignKey(
        DocumentoDrive, on_delete=models.CASCADE,
        related_name='versiones',
    )
    numero_version  = models.PositiveIntegerField('Versión')
    archivo         = models.FileField('Archivo', upload_to=_drive_upload_path)
    nombre_archivo  = models.CharField('Nombre original', max_length=500)
    tamaño_bytes    = models.PositiveBigIntegerField('Tamaño (bytes)', default=0)
    tipo_mime       = models.CharField('Tipo MIME', max_length=100, blank=True, default='')
    notas           = models.TextField(
        'Notas de versión', blank=True, default='',
        help_text='¿Qué cambió en esta versión?',
    )
    subido_por      = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name='versiones_drive',
    )

    class Meta:
        verbose_name        = 'Versión de Documento'
        verbose_name_plural = 'Versiones de Documento'
        ordering = ['-numero_version']
        unique_together = [('documento', 'numero_version')]

    def __str__(self):
        return f'{self.documento.titulo} v{self.numero_version}'

    @property
    def tamaño_legible(self):
        b = self.tamaño_bytes
        if b < 1_024:
            return f'{b} B'
        if b < 1_048_576:
            return f'{b / 1_024:.1f} KB'
        if b < 1_073_741_824:
            return f'{b / 1_048_576:.1f} MB'
        return f'{b / 1_073_741_824:.2f} GB'

    def es_imagen(self):
        return (self.tipo_mime or '').startswith('image/')

    def es_pdf(self):
        return self.tipo_mime == 'application/pdf'

    def icono_tipo(self):
        """Emoji según tipo de archivo."""
        m = self.tipo_mime or ''
        n = self.nombre_archivo.lower()
        if m.startswith('image/'):
            return '🖼️'
        if m == 'application/pdf' or n.endswith('.pdf'):
            return '📕'
        if any(n.endswith(e) for e in ('.xlsx', '.xls', '.csv')):
            return '📗'
        if any(n.endswith(e) for e in ('.docx', '.doc')):
            return '📘'
        if any(n.endswith(e) for e in ('.pptx', '.ppt')):
            return '📙'
        if any(n.endswith(e) for e in ('.zip', '.rar', '.7z')):
            return '🗜️'
        if m.startswith('video/'):
            return '🎬'
        if m.startswith('audio/'):
            return '🎵'
        return '📄'

    def es_video(self):
        """True si el archivo es un video."""
        m = self.tipo_mime or ''
        n = self.nombre_archivo.lower()
        return m.startswith('video/') or any(
            n.endswith(e) for e in ('.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv', '.wmv')
        )

    def es_audio(self):
        """True si el archivo es audio."""
        m = self.tipo_mime or ''
        n = self.nombre_archivo.lower()
        return m.startswith('audio/') or any(
            n.endswith(e) for e in ('.mp3', '.wav', '.ogg', '.m4a', '.flac', '.aac')
        )

    def es_texto(self):
        """True si el archivo es texto plano o código editable en línea."""
        m = self.tipo_mime or ''
        n = self.nombre_archivo.lower()
        _text_exts = (
            '.txt', '.md', '.markdown', '.csv', '.json', '.xml',
            '.yaml', '.yml', '.ini', '.cfg', '.env', '.py', '.js',
            '.ts', '.css', '.html', '.htm', '.sh', '.bat', '.sql',
            '.log', '.rst', '.toml',
        )
        return m.startswith('text/') or any(n.endswith(e) for e in _text_exts)

    def es_office(self):
        """True si el archivo es un documento de Office (Word, Excel, PowerPoint)."""
        n = self.nombre_archivo.lower()
        _office_exts = (
            '.docx', '.doc', '.xlsx', '.xls',
            '.pptx', '.ppt', '.odt', '.ods', '.odp',
        )
        return any(n.endswith(e) for e in _office_exts)

    def es_docx(self):
        """True si es Word/ODT (renderizable con mammoth.js)."""
        n = self.nombre_archivo.lower()
        return any(n.endswith(e) for e in ('.docx', '.doc', '.odt'))

    def es_xlsx(self):
        """True si es Excel/CSV (renderizable con SheetJS)."""
        n = self.nombre_archivo.lower()
        return any(n.endswith(e) for e in ('.xlsx', '.xls', '.ods', '.csv'))

    def es_pptx(self):
        """True si es PowerPoint (requiere Office Online o descarga)."""
        n = self.nombre_archivo.lower()
        return any(n.endswith(e) for e in ('.pptx', '.ppt', '.odp'))


# ============================================================
# FEDERACIÓN INTER-INSTITUCIONAL (SIGMA v2)
# ============================================================

class EntidadFederada(BaseModel):
    """
    Otra instancia de SIGMA con la que esta entidad tiene un acuerdo de federación.
    La autenticación M2M usa API Keys + HMAC-SHA256 para firmar payloads.
    """

    ESTADO_CHOICES = [
        ('activo',    'Activo'),
        ('pausado',   'Pausado'),
        ('revocado',  'Revocado'),
    ]

    nombre        = models.CharField('Nombre de la entidad', max_length=200)
    descripcion   = models.TextField('Descripción', blank=True, default='')
    url_base      = models.URLField('URL base de la instancia SIGMA', max_length=300)
    api_key_hash  = models.CharField('Hash de la API Key', max_length=128, blank=True, default='', editable=False)
    estado        = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='activo', db_index=True)
    ultimo_sync   = models.DateTimeField('Último sincronización', null=True, blank=True)
    configurado_por = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name='entidades_federadas',
    )

    class Meta:
        verbose_name        = 'Entidad Federada'
        verbose_name_plural = 'Entidades Federadas'
        ordering = ['nombre']

    def __str__(self):
        return f'{self.nombre} ({self.url_base})'


class AcuerdoFederacion(BaseModel):
    """
    Acuerdo granular de qué datos se comparten con una entidad federada.
    """

    TIPO_DATOS = [
        ('entregas_publicas',  'Entregas públicas'),
        ('estructura',         'Estructura organizativa'),
        ('estadisticas',       'Estadísticas agregadas'),
    ]

    DIRECCION_CHOICES = [
        ('enviar',   'Enviar datos a la entidad'),
        ('recibir',  'Recibir datos de la entidad'),
        ('bidireccional', 'Bidireccional'),
    ]

    entidad    = models.ForeignKey(EntidadFederada, on_delete=models.CASCADE, related_name='acuerdos')
    tipo_datos = models.CharField(max_length=30, choices=TIPO_DATOS)
    direccion  = models.CharField(max_length=20, choices=DIRECCION_CHOICES, default='bidireccional')
    activo     = models.BooleanField(default=True)
    notas      = models.TextField(blank=True, default='')

    class Meta:
        verbose_name        = 'Acuerdo de Federación'
        verbose_name_plural = 'Acuerdos de Federación'
        unique_together = [('entidad', 'tipo_datos', 'direccion')]

    def __str__(self):
        return f'{self.entidad.nombre} — {self.get_tipo_datos_display()} ({self.get_direccion_display()})'


class EventoFederado(models.Model):
    """
    Log de eventos recibidos o enviados a través del protocolo de federación.
    """

    TIPO_EVENTO = [
        ('entrega.nueva',          'Nueva entrega publicada'),
        ('estructura.actualizada', 'Estructura actualizada'),
        ('solicitud.webhook',      'Webhook entrante'),
    ]

    entidad     = models.ForeignKey(EntidadFederada, on_delete=models.CASCADE, related_name='eventos')
    tipo        = models.CharField(max_length=40, choices=TIPO_EVENTO, db_index=True)
    payload     = models.JSONField(default=dict)
    procesado   = models.BooleanField(default=False, db_index=True)
    error       = models.TextField(blank=True, default='')
    recibido_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name        = 'Evento Federado'
        verbose_name_plural = 'Eventos Federados'
        ordering = ['-recibido_en']

    def __str__(self):
        return f'{self.entidad.nombre} — {self.tipo} ({self.recibido_en.date()})'


# ============================================================
# PREDICCIÓN DE CUMPLIMIENTO (SIGMA v2)
# ============================================================

class PrediccionCumplimiento(models.Model):
    """
    Predicción calculada por Celery Beat cada noche.
    Scoring basado en ratio de entregas a tiempo del historial.

    Semáforo:
      verde  (≥85%): cumplimiento esperado
      amarillo (60–84%): riesgo moderado
      rojo   (<60%): riesgo alto
    """

    NIVEL_CHOICES = [
        ('verde',    'Verde — Bajo riesgo'),
        ('amarillo', 'Amarillo — Riesgo moderado'),
        ('rojo',     'Rojo — Riesgo alto'),
    ]

    unidad          = models.OneToOneField(
        UnidadOrganizativa, on_delete=models.CASCADE,
        related_name='prediccion_cumplimiento',
    )
    porcentaje      = models.FloatField('% cumplimiento histórico', default=0.0)
    nivel           = models.CharField(max_length=10, choices=NIVEL_CHOICES, default='amarillo', db_index=True)
    entregas_total  = models.PositiveIntegerField(default=0)
    entregas_tiempo = models.PositiveIntegerField('Entregas a tiempo', default=0)
    calculado_en    = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = 'Predicción de Cumplimiento'
        verbose_name_plural = 'Predicciones de Cumplimiento'
        ordering = ['nivel', 'porcentaje']

    def __str__(self):
        return f'{self.unidad.nombre} — {self.nivel} ({self.porcentaje:.1f}%)'

    @property
    def emoji(self) -> str:
        return {'verde': '🟢', 'amarillo': '🟡', 'rojo': '🔴'}.get(self.nivel, '⚪')