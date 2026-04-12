# SIGMA — Sistema Integrado de Gestión Municipal y Archivo

Sistema de gestión documental y archivo municipal desarrollado en Django para la administración de entregas de informes, solicitudes puntuales, comunicados, calendario de vencimientos, drive documental con versionado y auditoría, orientado a unidades organizativas de gobiernos locales.

## Características principales

- Gestión jerárquica de unidades organizativas (Concejo, Alcaldía, Direcciones, Departamentos, etc.).
- Entregas periódicas (mensuales, trimestrales, semestrales, anuales, puntuales) con archivos adjuntos.
- Solicitudes puntuales a unidades con seguimiento de respuestas.
- Plantillas de vaciado (formularios dinámicos configurables).
- Drive documental con versionado, carpetas y edición en línea vía OnlyOffice.
- Comunicados internos con control de lectura.
- Calendario de eventos y vencimientos.
- Auditoría completa de acciones y cambios.
- Exportación a Excel y PDF.
- Notificaciones por correo y, opcionalmente, SMS/WhatsApp (Twilio).
- Control de acceso por roles (super admin, admin, colaborador).

## Stack tecnológico

- **Backend:** Django 6.0.2 (Python 3.13)
- **Base de datos:** PostgreSQL 15+
- **Procesamiento de archivos:** openpyxl, xlsxwriter, python-docx, python-pptx, reportlab, Pillow
- **Autenticación:** Django auth + decoradores de rol personalizados
- **Edición de documentos:** OnlyOffice Document Server (Docker, opcional)
- **Túneles remotos:** Cloudflare Tunnel / ngrok (opcional)

## Requisitos

- Python 3.11 o superior
- PostgreSQL 15 o superior
- (Opcional) Docker Desktop para OnlyOffice

## Instalación

```bash
git clone https://github.com/<usuario>/SIGMA.git
cd SIGMA

# Crear entorno virtual
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac

# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
copy .env.example .env         # Windows
# cp .env.example .env         # Linux/Mac
# Editar .env con tus valores reales (DB_PASSWORD, SECRET_KEY, etc.)

# Preparar la base de datos
python manage.py migrate
python manage.py cargar_estructura

# Crear usuario administrador
python manage.py createsuperuser

# Iniciar servidor
python manage.py runserver
```

Abrir http://localhost:8000

## Cuentas de prueba (desarrollo)

Para crear cuentas de demostración con acceso rápido desde la pantalla de login:

```bash
python manage.py crear_usuarios_demo
```

Esto crea dos usuarios:
- **admin_demo** / `demo1234` — Super administrador
- **colaborador_demo** / `demo1234` — Colaborador asignado a una unidad organizativa

En la pantalla de login aparecerán botones de acceso rápido para estas cuentas.
Estas cuentas son **solo para desarrollo/demo** — desactivarlas antes de producción.

## Variables de entorno

Ver `.env.example` para la lista completa. Las claves mínimas:

| Variable | Descripción |
|----------|-------------|
| `SECRET_KEY` | Clave secreta de Django |
| `DEBUG` | Modo debug (`True`/`False`) |
| `DB_NAME` | Nombre de la base de datos |
| `DB_USER` | Usuario de PostgreSQL |
| `DB_PASSWORD` | Contraseña de PostgreSQL |
| `DB_HOST` | Host de la base de datos |
| `DB_PORT` | Puerto de PostgreSQL |
| `ALLOWED_HOSTS` | Hosts permitidos (separados por coma) |

## Estructura del proyecto

```
config/              # Configuración de Django (settings, urls, wsgi, asgi)
core/                # Aplicación principal
    models.py        # Modelos de datos
    views.py         # Vistas principales
    *_views.py       # Vistas por módulo (drive, calendario, etc.)
    templates/       # Plantillas HTML
    static/          # CSS, JS, imágenes
    migrations/      # Migraciones de BD
    management/
        commands/    # Comandos personalizados
media/               # Archivos subidos (no versionado)
logs/                # Logs de la aplicación
requirements.txt     # Dependencias Python
```

## Comandos útiles

| Comando | Descripción |
|---------|-------------|
| `python manage.py cargar_estructura` | Carga la estructura organizativa oficial |
| `python manage.py crear_usuarios_demo` | Crea cuentas de prueba |
| `python manage.py backup_bd` | Backup de la base de datos |
| `python manage.py enviar_recordatorios` | Envía recordatorios de vencimientos |

## OnlyOffice (opcional)

Para habilitar la edición en línea de documentos Office:

```bash
docker compose -f docker-compose.onlyoffice.yml up -d
```

Acceder a http://localhost:8080 para verificar que está activo.

## Scripts de inicio (Windows)

| Script | Descripción |
|--------|-------------|
| `INICIAR_SIGMA.bat` | Inicia todo (OnlyOffice + Django + Cloudflare) |
| `SIGMA_DJANGO.bat` | Solo el servidor Django |
| `SIGMA_CLOUDFLARE.bat` | Solo el túnel de Cloudflare |
| `BACKUP_SIGMA.bat` | Backup completo (BD + archivos) |

## Licencia

Este proyecto no tiene una licencia pública asignada. Todos los derechos reservados.
