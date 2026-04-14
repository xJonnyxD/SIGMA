"""
Configuración principal de SIGMA v2 — Plataforma de gestión documental
para entidades públicas con federación inter-institucional.
"""

from pathlib import Path
import os
from decouple import config, Csv

# Base del proyecto
BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================================
# SEGURIDAD
# ============================================================
SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='localhost,127.0.0.1', cast=Csv())

# Permitir dominios de túnel para acceso remoto (solo en DEBUG)
if DEBUG:
    ALLOWED_HOSTS += [
        '.trycloudflare.com',   # Cloudflare Tunnel (quick tunnel)
        '.ngrok-free.app',      # ngrok (fallback)
        '.ngrok-free.dev',
        '.ngrok.io',
    ]
    CSRF_TRUSTED_ORIGINS = [
        'https://*.trycloudflare.com',
        'https://*.ngrok-free.app',
        'https://*.ngrok-free.dev',
        'https://*.ngrok.io',
    ]

# ============================================================
# APLICACIONES
# ============================================================
INSTALLED_APPS = [
    'daphne',                                        # Debe ir ANTES de django.contrib.staticfiles
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # SIGMA
    'core',
    # PostgreSQL Full-Text Search + TrigramSimilarity
    'django.contrib.postgres',
    # API REST + Swagger
    'rest_framework',
    'drf_spectacular',
    # WebSockets
    'channels',
    # 2FA TOTP
    'django_otp',
    'django_otp.plugins.otp_totp',
    'django_otp.plugins.otp_static',
    # Celery Beat (tareas programadas)
    'django_celery_beat',
    'django_celery_results',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django_otp.middleware.OTPMiddleware',           # 2FA — después de AuthenticationMiddleware
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
ASGI_APPLICATION = 'config.asgi.application'

TEMPLATES = [    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.notificaciones',
                'core.context_processors.identidad_entidad',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ============================================================
# IDENTIDAD DE LA ENTIDAD (personalizable por instalación)
# ============================================================
SIGMA_NOMBRE_ENTIDAD = config('SIGMA_NOMBRE_ENTIDAD', default='Entidad Pública')
SIGMA_NOMBRE_CORTO   = config('SIGMA_NOMBRE_CORTO',   default='SIGMA')
SIGMA_FEDERACION_KEY = config('SIGMA_FEDERACION_KEY',  default='')  # API Key para federación M2M

# ============================================================
# BASE DE DATOS
# ============================================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': config('DB_NAME', default='sigma_db'),
        'USER': config('DB_USER', default='postgres'),
        'PASSWORD': config('DB_PASSWORD'),
        'HOST': config('DB_HOST', default='localhost'),
        'PORT': config('DB_PORT', default='5432'),
    }
}

# ============================================================
# REDIS — URL compartida por cache, Channels y Celery
# ============================================================
REDIS_URL = config('REDIS_URL', default='redis://127.0.0.1:6379/0')

# ============================================================
# CACHE — django-redis (10x más rápido que DB queries)
# ============================================================
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': REDIS_URL,
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'SOCKET_CONNECT_TIMEOUT': 5,
            'SOCKET_TIMEOUT': 5,
            'IGNORE_EXCEPTIONS': True,   # Si Redis cae, sigue funcionando sin cache
        },
        'KEY_PREFIX': 'sigma',
        'TIMEOUT': 300,                  # TTL por defecto: 5 minutos
    }
}

# ============================================================
# DJANGO CHANNELS — WebSockets en tiempo real
# ============================================================
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [REDIS_URL],
        },
    },
}

# ============================================================
# CELERY — Tareas asíncronas y programadas
# ============================================================
CELERY_BROKER_URL         = config('CELERY_BROKER_URL', default=REDIS_URL)
CELERY_RESULT_BACKEND     = 'django-db'          # Resultados en PostgreSQL
CELERY_CACHE_BACKEND      = 'default'
CELERY_ACCEPT_CONTENT     = ['json']
CELERY_TASK_SERIALIZER    = 'json'
CELERY_RESULT_SERIALIZER  = 'json'
CELERY_TIMEZONE           = 'America/El_Salvador'
CELERY_BEAT_SCHEDULER     = 'django_celery_beat.schedulers:DatabaseScheduler'

# Tareas programadas por defecto (también configurables vía Django Admin → Periodic Tasks)
CELERY_BEAT_SCHEDULE = {
    'calcular-predicciones-noche': {
        'task': 'sigma.calcular_predicciones',
        'schedule': 7200,   # cada 2 horas en desarrollo; en prod usar cron '0 2 * * *'
    },
    'sincronizar-federadas': {
        'task': 'sigma.sincronizar_federadas',
        'schedule': 1800,   # cada 30 minutos
    },
    'verificar-integridad-semanal': {
        'task': 'sigma.verificar_integridad',
        'schedule': 604800,  # cada 7 días
    },
}

# ============================================================
# DJANGO REST FRAMEWORK + SWAGGER
# ============================================================
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'SIGMA API',
    'DESCRIPTION': 'API REST para federación inter-institucional y acceso externo a SIGMA.',
    'VERSION': '2.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# ============================================================
# DJANGO-RATELIMIT — Protección brute-force en login
# ============================================================
RATELIMIT_ENABLE         = True
RATELIMIT_USE_CACHE      = 'default'
RATELIMIT_FAIL_OPEN      = False             # Si cache falla, BLOQUEA (seguro por defecto)

# ============================================================
# VALIDACIÓN DE CONTRASEÑAS
# ============================================================
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ============================================================
# INTERNACIONALIZACIÓN
# ============================================================
LANGUAGE_CODE = 'es-es'
TIME_ZONE = 'America/El_Salvador'
USE_I18N = True
USE_TZ = True

# ============================================================
# ARCHIVOS ESTÁTICOS Y MEDIA
# ============================================================
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ============================================================
# AUTENTICACIÓN
# ============================================================
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/visor-maestro/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

# ============================================================
# CLAVE PRIMARIA POR DEFECTO
# ============================================================
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ============================================================
# CORREO ELECTRÓNICO (SMTP)
# ============================================================
# EMAIL_BACKEND por defecto muestra emails en consola.
# Para producción, configura en .env:
#   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
#   EMAIL_HOST=smtp.gmail.com
#   EMAIL_HOST_USER=tu@correo.com
#   EMAIL_HOST_PASSWORD=contraseña_o_app_password
EMAIL_BACKEND       = config('EMAIL_BACKEND',       default='django.core.mail.backends.console.EmailBackend')
EMAIL_HOST          = config('EMAIL_HOST',          default='smtp.gmail.com')
EMAIL_PORT          = config('EMAIL_PORT',          default=587, cast=int)
EMAIL_USE_TLS       = config('EMAIL_USE_TLS',       default=True, cast=bool)
EMAIL_HOST_USER     = config('EMAIL_HOST_USER',     default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL  = config('DEFAULT_FROM_EMAIL',  default='SIGMA <noreply@sigma.local>')

# ============================================================
# TWILIO (SMS / WHATSAPP) — Opcional
# ============================================================
# Dejar en blanco si no se usa Twilio.
# WhatsApp requiere número aprobado o sandbox de Twilio.
TWILIO_ACCOUNT_SID = config('TWILIO_ACCOUNT_SID', default='')
TWILIO_AUTH_TOKEN  = config('TWILIO_AUTH_TOKEN',  default='')
TWILIO_FROM_NUMBER = config('TWILIO_FROM_NUMBER', default='')   # Ej: +15551234567

# ============================================================
# DRIVE — VISOR DE OFFICE ONLINE
# ============================================================
# URL pública del servidor (sin barra final).
# Si se configura, los archivos Word/Excel/PPT se pueden visualizar
# y editar en línea usando Microsoft Office Online (gratuito).
# Requiere que el servidor sea accesible desde internet.
# Ej: https://sigma.alcaldia.gob.sv
SIGMA_PUBLIC_BASE_URL = config('SIGMA_PUBLIC_BASE_URL', default='')

# ============================================================
# ONLYOFFICE DOCUMENT SERVER
# ============================================================
# Para editar Word/Excel/PowerPoint en línea.
# Requiere OnlyOffice Document Server corriendo (Docker).
# Ver: docker-compose.onlyoffice.yml
ONLYOFFICE_URL          = config('ONLYOFFICE_URL', default='')            # Ej: http://localhost:8080
ONLYOFFICE_JWT_SECRET   = config('ONLYOFFICE_JWT_SECRET', default='')     # Mismo valor que JWT_SECRET en Docker
ONLYOFFICE_CALLBACK_URL = config('ONLYOFFICE_CALLBACK_URL', default='')   # URL donde OnlyOffice alcanza a Django
                                                                          # Ej: http://host.docker.internal:8000

# ============================================================
# SESIONES
# ============================================================
SESSION_COOKIE_AGE = 60 * 60 * 8          # 8 horas (en segundos)
SESSION_COOKIE_HTTPONLY = True             # JS no puede leer la cookie
SESSION_COOKIE_SAMESITE = 'Lax'           # Protección CSRF básica
SESSION_EXPIRE_AT_BROWSER_CLOSE = True    # Expira al cerrar el navegador

# ============================================================
# HEADERS DE SEGURIDAD HTTP (activos solo en producción)
# ============================================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000         # 1 año
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True           # Cookie solo via HTTPS
    CSRF_COOKIE_SECURE = True              # CSRF solo via HTTPS
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')  # Trust X-Forwarded-Proto from reverse proxy

SECURE_CONTENT_TYPE_NOSNIFF = True        # Evita MIME-sniffing
SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = 'DENY'                  # Protección contra clickjacking

# ============================================================
# LÍMITE DE CARGA DE ARCHIVOS
# ============================================================
MAX_UPLOAD_SIZE = 10 * 1024 * 1024        # 10 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE

# ============================================================
# LOGGING
# ============================================================
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {asctime} {module}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
        'file_errors': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'errors.log',
            'maxBytes': 5 * 1024 * 1024,  # 5 MB
            'backupCount': 5,
            'formatter': 'verbose',
            'level': 'ERROR',
        },
        'file_app': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'sigma.log',
            'maxBytes': 10 * 1024 * 1024,  # 10 MB
            'backupCount': 3,
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file_errors'],
            'level': 'WARNING',
            'propagate': False,
        },
        'core': {
            'handlers': ['console', 'file_app'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
    },
}