"""
Comando de gestión para cargar la estructura organizativa oficial de la
Alcaldía de San Salvador Centro (Versión 04 — vigente desde 17/11/2025).

Uso:
    python manage.py cargar_estructura
    python manage.py cargar_estructura --limpiar   # elimina registros existentes primero
"""

import logging
from django.core.management.base import BaseCommand
from django.db import transaction
from core.models import UnidadOrganizativa

logger = logging.getLogger(__name__)


def _secciones_distrito(nombre_distrito):
    """
    Retorna la estructura estándar de departamentos y secciones
    que se repite en cada dirección de distrito.
    """
    return [
        {
            'nombre': f'Departamento de Desarrollo Municipal — {nombre_distrito}',
            'tipo': 'departamento',
        },
        {
            'nombre': f'Departamento de Administración — {nombre_distrito}',
            'tipo': 'departamento',
        },
        {
            'nombre': f'Departamento de Finanzas — {nombre_distrito}',
            'tipo': 'departamento',
            'hijas': [
                {'nombre': f'Sección de Contabilidad — {nombre_distrito}', 'tipo': 'unidad'},
                {'nombre': f'Sección de Presupuesto — {nombre_distrito}', 'tipo': 'unidad'},
                {'nombre': f'Sección de Tesorería — {nombre_distrito}', 'tipo': 'unidad'},
            ],
        },
        {'nombre': f'Área de Compras — {nombre_distrito}', 'tipo': 'unidad'},
        {'nombre': f'Área Legal — {nombre_distrito}', 'tipo': 'unidad'},
        {'nombre': f'Área de Tecnologías de la Información — {nombre_distrito}', 'tipo': 'unidad'},
        {'nombre': f'Sección de Catastro — {nombre_distrito}', 'tipo': 'unidad'},
        {'nombre': f'Sección de Gestión Tributaria — {nombre_distrito}', 'tipo': 'unidad'},
        {
            'nombre': f'Sección de Registros y Servicios a los Ciudadanos — {nombre_distrito}',
            'tipo': 'unidad',
        },
        {
            'nombre': f'Sección de Gestión de Recursos y Servicios — {nombre_distrito}',
            'tipo': 'unidad',
        },
        {'nombre': f'Sección del Talento Humano — {nombre_distrito}', 'tipo': 'unidad'},
        {'nombre': f'Sección de Desarrollo Urbano — {nombre_distrito}', 'tipo': 'unidad'},
        {
            'nombre': f'Sección de Parques, Plazas y Zonas Verdes — {nombre_distrito}',
            'tipo': 'unidad',
        },
        {'nombre': f'Sección de Protección Civil — {nombre_distrito}', 'tipo': 'unidad'},
    ]


# ============================================================
# ESTRUCTURA OFICIAL — MOF-CM-00-01.01 v4 (17/11/2025)
# Cada nodo: {'nombre': str, 'tipo': str, 'hijas': [...]}
# ============================================================

ESTRUCTURA = {
    'nombre': 'Concejo Municipal',
    'tipo': 'concejo',
    'hijas': [
        {'nombre': 'Sindicatura', 'tipo': 'sindicatura'},
        {'nombre': 'Secretaría Municipal', 'tipo': 'secretaria'},
        {'nombre': 'Auditoría Interna', 'tipo': 'otro'},
        {'nombre': 'Auditoría Externa', 'tipo': 'otro'},
        {'nombre': 'Comité de Función de Cumplimiento', 'tipo': 'comite'},
        {'nombre': 'Instituto Municipal de Deportes y Recreación', 'tipo': 'instituto'},
        {'nombre': 'Centro de Formación Laboral', 'tipo': 'otro'},
        {
            'nombre': 'Administración General de Cementerios del Municipio de San Salvador Centro',
            'tipo': 'otro',
        },
        {
            'nombre': 'Dirección Municipal para la Gestión Sustentable de Desechos Sólidos',
            'tipo': 'otro',
        },
        {'nombre': 'Comité de Festejos de la Ciudad de San Salvador', 'tipo': 'comite'},
        {'nombre': 'Secretaría de Cultura de San Salvador Centro', 'tipo': 'secretaria'},
        {
            'nombre': 'Secretaría de la Mujer y Familia de la Ciudad de San Salvador',
            'tipo': 'secretaria',
        },
        {'nombre': 'Administración Municipal de Mercados', 'tipo': 'otro'},
        {
            'nombre': 'Alcalde',
            'tipo': 'alcalde',
            'hijas': [
                # ---- Dependencias directas ----
                {'nombre': 'Gerencia de Prensa y Redacción', 'tipo': 'gerencia'},
                {'nombre': 'Gerencia de Comunicación e Imagen Institucional', 'tipo': 'gerencia'},
                {'nombre': 'Unidad de Compras Públicas', 'tipo': 'unidad'},
                {'nombre': 'Gerencia Legal', 'tipo': 'gerencia'},
                {'nombre': 'Cuerpo de Agentes Metropolitanos', 'tipo': 'otro'},
                {
                    'nombre': 'Unidad de Acceso a la Información Pública y Transparencia',
                    'tipo': 'unidad',
                },
                {
                    'nombre': 'Unidad de Atención a Salvadoreños en el Exterior',
                    'tipo': 'unidad',
                },
                {'nombre': 'Oficialía de Cumplimiento', 'tipo': 'otro'},
                # ---- Finanzas ----
                {
                    'nombre': 'Finanzas',
                    'tipo': 'gerencia',
                    'hijas': [
                        {'nombre': 'Tesorería', 'tipo': 'departamento'},
                        {'nombre': 'Contabilidad', 'tipo': 'departamento'},
                        {'nombre': 'Presupuesto', 'tipo': 'departamento'},
                        {'nombre': 'Innovación', 'tipo': 'departamento'},
                    ],
                },
                # ---- Dirección de Administración ----
                {
                    'nombre': 'Dirección de Administración',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Gerencia del Talento Humano',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Departamento de Administración de Personal',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Departamento de Capacitación',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Departamento de Prestaciones al Personal',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Registro de la Carrera Administrativa Municipal',
                                    'tipo': 'otro',
                                },
                            ],
                        },
                        {
                            'nombre': 'Gerencia de Gestión de Recursos y Servicios',
                            'tipo': 'gerencia',
                            'hijas': [
                                {'nombre': 'Departamento de Almacén General', 'tipo': 'departamento'},
                                {'nombre': 'Departamento de Servicios Generales', 'tipo': 'departamento'},
                                {'nombre': 'Departamento de Control de Bienes', 'tipo': 'departamento'},
                                {'nombre': 'Departamento de Taller Automotriz', 'tipo': 'departamento'},
                                {'nombre': 'Departamento de Transporte', 'tipo': 'departamento'},
                            ],
                        },
                        {
                            'nombre': 'Gerencia de Registros y Servicios a los Ciudadanos',
                            'tipo': 'gerencia',
                            'hijas': [
                                {'nombre': 'Registro del Estado Familiar', 'tipo': 'departamento'},
                            ],
                        },
                    ],
                },
                # ---- Dirección de Desarrollo Municipal ----
                {
                    'nombre': 'Dirección de Desarrollo Municipal',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Gerencia de Desarrollo Urbano',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Subgerencia de Urbanismo',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento de Planificación Urbana',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Control Urbano',
                                            'tipo': 'departamento',
                                        },
                                    ],
                                },
                                {
                                    'nombre': 'Subgerencia de Servicios Urbanos',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento de Diseño y Supervisión de Obra Civil',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Ejecución de Proyectos Municipales',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Mantenimiento Vial',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Electricidad',
                                            'tipo': 'departamento',
                                        },
                                        {'nombre': 'Departamento de Talleres', 'tipo': 'departamento'},
                                    ],
                                },
                            ],
                        },
                        {
                            'nombre': 'Gerencia Ambiental',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Departamento de Protección Civil',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Departamento de Promoción de Salud',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Subgerencia de Participación Ciudadana y Proyección Social',
                                    'tipo': 'subgerencia',
                                },
                            ],
                        },
                        {
                            'nombre': 'Gerencia de Centros Comerciales Municipales',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Unidad de Parques, Plazas y Zonas Verdes',
                                    'tipo': 'unidad',
                                },
                                {
                                    'nombre': 'Departamento de Revitalización del Centro Histórico',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Unidad Técnica del Comercio en el Espacio Público',
                                    'tipo': 'unidad',
                                },
                            ],
                        },
                        {
                            'nombre': 'Gerencia de Cooperación y Relaciones Internacionales',
                            'tipo': 'gerencia',
                        },
                    ],
                },
                # ---- Dirección Tributaria y Catastral ----
                {
                    'nombre': 'Dirección Tributaria y Catastral',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Gerencia de Gestión Tributaria',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Subgerencia de Impuestos',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento de Intervención Tributaria',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Registro y Control de Impuestos',
                                            'tipo': 'departamento',
                                        },
                                    ],
                                },
                                {
                                    'nombre': 'Subgerencia de Administración Tributaria y Cobro',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento de Gestión de Cobro',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Control de Puntos de Atención Empresarial',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Licencias, Matrículas y Permisos',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Fiscalización Tributaria Municipal',
                                            'tipo': 'departamento',
                                        },
                                    ],
                                },
                                {
                                    'nombre': 'Departamento de Análisis y Aplicaciones Tributarias',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Departamento de Gestión de Impuestos Distritales',
                                    'tipo': 'departamento',
                                },
                                {
                                    'nombre': 'Unidad Técnica Financiera Zona 1-2-3-4-5-6',
                                    'tipo': 'unidad',
                                },
                            ],
                        },
                        {
                            'nombre': 'Gerencia de Catastro',
                            'tipo': 'gerencia',
                            'hijas': [
                                {
                                    'nombre': 'Subgerencia Técnica de Catastro',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento Técnico de Catastro',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Análisis y Aplicaciones Catastrales',
                                            'tipo': 'departamento',
                                        },
                                    ],
                                },
                                {
                                    'nombre': 'Subgerencia de Trámites Catastrales',
                                    'tipo': 'subgerencia',
                                    'hijas': [
                                        {
                                            'nombre': 'Departamento de Resoluciones Catastrales',
                                            'tipo': 'departamento',
                                        },
                                        {
                                            'nombre': 'Departamento de Monitoreo Catastral',
                                            'tipo': 'departamento',
                                        },
                                    ],
                                },
                            ],
                        },
                    ],
                },
                # ---- Distrito San Salvador Sede ----
                {
                    'nombre': 'Distrito San Salvador Sede (Zonas 1-6 y 8-9)',
                    'tipo': 'otro',
                    'hijas': [
                        {'nombre': 'Zona 1-2-3-4-5-6', 'tipo': 'otro'},
                    ],
                },
                # ---- Distritos ----
                {
                    'nombre': 'Dirección de Distrito Ayutuxtepeque',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Subdirección de Distrito Ayutuxtepeque',
                            'tipo': 'subdireccion',
                            'hijas': _secciones_distrito('Ayutuxtepeque'),
                        },
                    ],
                },
                {
                    'nombre': 'Dirección de Distrito Mejicanos',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Subdirección de Distrito Mejicanos',
                            'tipo': 'subdireccion',
                            'hijas': _secciones_distrito('Mejicanos'),
                        },
                    ],
                },
                {
                    'nombre': 'Dirección de Distrito Cuscatancingo',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Subdirección de Distrito Cuscatancingo',
                            'tipo': 'subdireccion',
                            'hijas': _secciones_distrito('Cuscatancingo'),
                        },
                    ],
                },
                {
                    'nombre': 'Dirección de Distrito Ciudad Delgado',
                    'tipo': 'direccion',
                    'hijas': [
                        {
                            'nombre': 'Subdirección de Distrito Ciudad Delgado',
                            'tipo': 'subdireccion',
                            'hijas': _secciones_distrito('Ciudad Delgado'),
                        },
                    ],
                },
            ],
        },
    ],
}


class Command(BaseCommand):
    help = 'Carga la estructura organizativa oficial de la Alcaldía de San Salvador Centro v4.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limpiar',
            action='store_true',
            help='Elimina todas las unidades existentes antes de cargar.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options['limpiar']:
            self.stdout.write(self.style.WARNING('Eliminando unidades existentes...'))
            UnidadOrganizativa.objects.all().delete()
            self.stdout.write(self.style.SUCCESS('Unidades eliminadas.\n'))

        creadas = [0]
        actualizadas = [0]

        def procesar_nodo(nodo, padre=None):
            nombre = nodo['nombre']
            tipo = nodo['tipo']

            # update_or_create usando nombre + padre como clave única
            obj, nuevo = UnidadOrganizativa.objects.update_or_create(
                nombre=nombre,
                padre=padre,
                defaults={'tipo': tipo, 'activo': True},
            )

            if nuevo:
                creadas[0] += 1
                indent = '  ' * (obj.nivel + 1)
                self.stdout.write(f'{indent}+ {nombre} [{tipo}]')
            else:
                actualizadas[0] += 1

            for hija in nodo.get('hijas', []):
                procesar_nodo(hija, padre=obj)

        self.stdout.write(self.style.HTTP_INFO('Cargando estructura organizativa...\n'))
        procesar_nodo(ESTRUCTURA)

        self.stdout.write(
            self.style.SUCCESS(
                f'\nEstructura cargada exitosamente:'
                f'\n  Creadas:      {creadas[0]}'
                f'\n  Actualizadas: {actualizadas[0]}'
                f'\n  Total:        {UnidadOrganizativa.objects.count()} unidades'
            )
        )
