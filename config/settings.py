"""
Configuración principal de SIGMA - Sistema Municipal de Gestión de Archivos.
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
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.notificaciones',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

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
DEFAULT_FROM_EMAIL  = config('DEFAULT_FROM_EMAIL',  default='SIGMA Alcaldía <noreply@alcaldia.gob.sv>')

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