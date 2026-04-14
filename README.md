# SIGMA — Sistema Integrado de Gestión Institucional

Plataforma de gestión documental para entidades públicas. Diseñada para administrar entregas de informes, solicitudes, comunicados, auditoría y documentos internos en gobiernos locales e instituciones del estado.

**Versión:** v1.2 · [Ver cambios](#versiones)

---

## Módulos principales

- Gestión jerárquica de unidades organizativas (Concejo, Dirección, Departamento, Unidad, etc.)
- Entregas periódicas (mensual, trimestral, semestral, anual, puntual) con archivos adjuntos
- Solicitudes puntuales con seguimiento de respuestas
- Plantillas de vaciado (formularios dinámicos configurables)
- Drive documental con versionado, carpetas y edición en línea (OnlyOffice)
- Comunicados internos con control de lectura
- Calendario de eventos y vencimientos
- Auditoría criptográfica con hash chain SHA-256
- Firma digital de documentos con QR de verificación pública
- Notificaciones en tiempo real (WebSockets)
- Exportación a Excel y PDF
- Notificaciones por correo y SMS/WhatsApp (Twilio, opcional)
- Control de acceso por roles: super admin, admin, colaborador

---

## Stack tecnológico — v1.2

| Tecnología | Versión | Función |
|---|---|---|
| Django | 6.0.2 | Framework backend |
| PostgreSQL | 15+ | Base de datos + Full-Text Search |
| Redis | 7+ | Cache + WebSockets + Celery broker |
| Django Channels | 4.1 | WebSockets en tiempo real |
| Celery | 5.4 | Tareas asíncronas y programadas |
| Django REST Framework | 3.15 | API REST para federación |
| django-otp | 1.5 | 2FA TOTP (Google Authenticator) |
| django-ratelimit | 4.1 | Protección brute-force en login |
| django-redis | 5.4 | Cache Redis backend |
| htmx | 2.0 | Búsqueda en vivo sin SPA |
| Alpine.js | 3.14 | Micro-reactividad JS |
| cryptography | 44 | Hash chain SHA-256 + HMAC |
| qrcode | 8.0 | QR de verificación de documentos |
| Nginx + Gunicorn + Daphne | — | Stack de producción Ubuntu Server |

---

## Instalación — Desarrollo local

```bash
git clone https://github.com/xJonnyxD/SIGMA.git
cd SIGMA

# Entorno virtual
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac

# Dependencias
pip install -r requirements.txt

# Variables de entorno
copy .env.example .env         # Windows
# cp .env.example .env         # Linux/Mac
# Editar .env con SECRET_KEY, DB_PASSWORD, etc.

# Base de datos
python manage.py migrate
python manage.py cargar_estructura

# Activar extensión para búsqueda (una vez)
# psql -d sigma_db -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"

# Usuario administrador
python manage.py createsuperuser

# Servidor de desarrollo
python manage.py runserver
```

Abrir http://localhost:8000

### Con WebSockets (Daphne)

```bash
# Requiere Redis corriendo: redis-server
daphne -b 127.0.0.1 -p 8000 config.asgi:application

# Worker Celery (segunda terminal)
celery -A config worker -l info

# Celery Beat (tercera terminal)
celery -A config beat -l info
```

---

## Cuentas de prueba (desarrollo)

```bash
python manage.py crear_usuarios_demo
```

| Usuario | Contraseña | Rol |
|---|---|---|
| `admin_demo` | `demo1234` | Super administrador |
| `colaborador_demo` | `demo1234` | Colaborador estándar |

En la pantalla de login aparecen botones de acceso rápido. **Desactivar antes de producción.**

---

## Variables de entorno

Ver `.env.example` para la lista completa.

| Variable | Descripción |
|---|---|
| `SECRET_KEY` | Clave secreta Django |
| `DEBUG` | `True` (desarrollo) / `False` (producción) |
| `DB_PASSWORD` | Contraseña PostgreSQL |
| `ALLOWED_HOSTS` | Hosts permitidos (coma-separados) |
| `SIGMA_NOMBRE_ENTIDAD` | Nombre de tu institución |
| `SIGMA_FEDERACION_KEY` | API Key para federación M2M |
| `REDIS_URL` | URL de Redis (default: `redis://127.0.0.1:6379/0`) |

---

## Deploy en producción (Ubuntu Server)

Ver [`deploy/README-deploy.md`](deploy/README-deploy.md) para la guía completa.

Incluye configuración de:
- Nginx (reverse proxy + archivos estáticos)
- Gunicorn (HTTP workers)
- Daphne (WebSocket / ASGI)
- Celery worker + Celery Beat (tareas programadas)
- Todos como servicios systemd con arranque automático

---

## Comandos disponibles

| Comando | Descripción |
|---|---|
| `python manage.py cargar_estructura` | Carga estructura organizativa base |
| `python manage.py crear_usuarios_demo` | Crea cuentas de prueba |
| `python manage.py calcular_predicciones` | Recalcula semáforo de cumplimiento |
| `python manage.py verificar_integridad_auditoria` | Verifica hash chain del log de auditoría |
| `python manage.py sincronizar_federadas` | Sincroniza con entidades federadas |
| `python manage.py backup_bd` | Backup de la base de datos |
| `python manage.py enviar_recordatorios` | Envía recordatorios de vencimientos |

---

## Estructura del proyecto

```
config/              # Configuración Django (settings, urls, asgi, celery)
core/                # Aplicación principal
    models.py        # Modelos de datos
    views.py         # Vistas principales
    *_views.py       # Módulos: federacion, auditoria, drive, calendario...
    api_views.py     # API REST (federación M2M)
    auth_views.py    # Login con rate limiting + 2FA TOTP
    consumers.py     # WebSocket consumers (Channels)
    tasks.py         # Tareas Celery
    signals.py       # Señales Django
    templates/       # Plantillas HTML
    static/          # CSS, JS, SVG icons, PWA manifest
    migrations/      # Migraciones de BD
    management/
        commands/    # Comandos personalizados
deploy/              # Archivos de deploy para Ubuntu Server
media/               # Archivos subidos (no versionado)
logs/                # Logs de la aplicación
```

---

## OnlyOffice (edición en línea, opcional)

```bash
docker compose -f docker-compose.onlyoffice.yml up -d
```

Acceder a http://localhost:8080 para verificar que está activo.

---

## Versiones

### v1.2 — 2026
- Federación inter-institucional con API Key + HMAC-SHA256 (M2M entre instancias SIGMA)
- Autenticación de dos factores TOTP (Google Authenticator, FreeOTP)
- Protección brute-force en login con rate limiting por IP
- Auditoría criptográfica con hash chain SHA-256 verificable públicamente
- Firma digital de documentos con QR de verificación
- Motor de predicción de cumplimiento (semáforo de riesgo por unidad)
- Notificaciones en tiempo real vía WebSockets (Django Channels + Redis)
- Búsqueda global con PostgreSQL Full-Text Search + htmx (resultados en vivo)
- Modo oscuro con toggle persistente en navbar
- Cache Redis en consultas pesadas (10x más rápido)
- PWA: instalable como app nativa (manifest + service worker)
- API REST con documentación Swagger auto-generada
- Celery Beat: tareas programadas (predicciones, sync, integridad)
- Deploy listo para Ubuntu Server: Nginx + Gunicorn + Daphne + systemd

### v1.0 — 2025
- Versión inicial: gestión documental municipal base

---

## Licencia

Este proyecto no tiene una licencia pública asignada. Todos los derechos reservados.
