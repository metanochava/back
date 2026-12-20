import os
from datetime import timedelta
from pathlib import Path
from corsheaders.defaults import default_headers
from django_resaas.saas.core.utils import get_cors_origins



from dotenv import load_dotenv
load_dotenv()


# --------------------------
# BASE
# --------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000

API = os.environ.get("START_API_URL")
DEPLOY_TOKEN=os.environ.get("DEPLOY_TOKEN")
SECRET_KEY = os.environ.get("SECRET_KEY")

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'useraccess.User'




def _env_flag(name, default="0"):
    # "1"/"0" (and true/false, yes/no, on/off); anything else is refused
    # instead of being guessed - a typo must never turn DEBUG on.
    value = os.environ.get(name, default).strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off", ""):
        return False
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(f"{name} must be 0 or 1.")


# 0 (the default) in production: with DEBUG on, any error page shows the
# URLconf, settings and local variables to whoever triggers it.
DEBUG = _env_flag("DEBUG")
TIME_ZONE = os.environ.get("TIME_ZONE")

# Celery (saas/celery.py): broker = the local Redis (CELERY_BROKER_URL in .env).
# Without a broker the outbox keeps notifications pending and retries them.
# Notifications kill switch (django_resaas.notifications): opt-in per
# environment through .env, off when unset (pro stays off until enabled there)
NOTIFICATIONS_ENABLED = bool(int(os.environ.get("NOTIFICATIONS_ENABLED", "0")))
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL")
CELERY_TASK_ALWAYS_EAGER = bool(int(os.environ.get("CELERY_TASK_ALWAYS_EAGER", "0")))
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ACKS_LATE = True

# laboratorio (the former lab-manager/config/lab.conf): virtual machines of the
# virtual labs, one Docker container per student. Every key may come from .env.
LABORATORIO = {
    "DEFAULT_IMAGE": os.environ.get("LAB_DEFAULT_IMAGE", "ubuntu-lab:1"),
    "RAM": os.environ.get("LAB_RAM", "1024m"),
    "CPUS": os.environ.get("LAB_CPUS", "1"),
    "RESTART_POLICY": os.environ.get("LAB_RESTART_POLICY", "unless-stopped"),
    "NETWORK_PREFIX": os.environ.get("LAB_NETWORK_PREFIX", "labmgr"),
    "VOLUME_PREFIX": os.environ.get("LAB_VOLUME_PREFIX", "labmgr"),
    # nothing in the image listens on 443: published only when enabled
    "HTTPS_ENABLED": os.environ.get("LAB_HTTPS_ENABLED", "false") == "true",
    "SSH_PASSWORD_AUTH": os.environ.get("LAB_SSH_PASSWORD_AUTH", "yes"),
    "SSH_AUTHORIZED_KEYS": os.environ.get("LAB_SSH_AUTHORIZED_KEYS", ""),
    "SUDO": os.environ.get("LAB_SUDO", "false"),
    # where students connect (ssh user@PUBLIC_HOST -p <port>)
    "PUBLIC_HOST": os.environ.get("LAB_PUBLIC_HOST", ""),
    "BACKUP_DIR": os.environ.get("LAB_BACKUP_DIR", os.path.join(BASE_DIR, "backups", "laboratory")),
    "DOCKER_TIMEOUT": int(os.environ.get("LAB_DOCKER_TIMEOUT", "120")),
}
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
LANGUAGE_CODE = 'EN-US'

# --------------------------
# URLs e Hosts
# --------------------------

# --------------------------
# Aplicações
# --------------------------

# modules activated for every new EntityType, besides the framework's own
# (django_resaas.saas.core.services.bootstrap_service.default_modules)
RESAAS_DEFAULT_MODULES = ["hr"]

MY_APPS = [
    'django_resaas.saas',
    'django_resaas.organizations',
    'django_resaas.useraccess',
    'django_resaas.notifications',
    'django_resaas.settings',
    'django_resaas.menu',
    'django_resaas.documents',
    'django_resaas.reports',
    'django_resaas.workflow',

    'catalog',    # goods, services, categories, variants, prices (horizontal)
    'inventory',
    'sales',
    'hr',  # HR module of this application (was django_resaas.hr)


    'health',
    'pharmacy',
    'purchases',
    'accounting',
    'crm',
    'academic',  # the former 'ensino' (docs/progress/ensino-modular.md)
    'pedagogy',  # ReSaaS Ensino: lessons, digital board, assignments (docs/progress/ensino-modular.md)
    'laboratory',  # ReSaaS Ensino: rooms, workstations, lab sessions, remote access (docs/progress/ensino-modular.md)
    'hospitality',  # bars and restaurants: tables, QR codes, customer requests
]


    
INSTALLED_APPS = MY_APPS + [

    'djmoney',

    'django_resaas.saas.admin_config.ResaasAdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',  # CORS

    # DRF
    'django_filters',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'rest_framework.authtoken',  # só para validação de permissão
]


ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "").split(",")
CORS_ORIGIN_ALLOW_ALL = False
# CORS_ALLOWED_ORIGINS = get_cors_origins()
CORS_ALLOW_HEADERS = list(default_headers) + os.environ.get("CORS_ALLOW_HEADERS", "").split(",")
CORS_ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https://.*\.mytech\.co\.mz$",
]

# Em DEBUG, permite qualquer porta local (quasar dev muda de porta
# consoante o que estiver ocupado) — nunca em produção (DEBUG=0).
if DEBUG:
    CORS_ALLOWED_ORIGIN_REGEXES.append(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")
CORS_ORIGIN_WHITELIST = CORS_ALLOWED_ORIGINS
# the HttpOnly refresh cookie (django_resaas core/services/refresh_cookie.py):
# the frontends of the API's own site send it with their requests
CORS_ALLOW_CREDENTIALS = True
RESAAS_REFRESH_COOKIE_SITES = ["mytech.co.mz"]
# the browser reads a PDF's file name (django_resaas PDF()) from this header
CORS_EXPOSE_HEADERS = ["Content-Disposition"]
CSRF_TRUSTED_ORIGINS = os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",")
# outside DEBUG the session/CSRF cookies (admin) only travel over HTTPS;
# HTTPS redirect and HSTS are set by the web server in front of gunicorn
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# --------------------------
# Middleware
# --------------------------
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',


    'django_resaas.saas.core.middleware.file_access.FileAccessMiddleware',
    'django_resaas.saas.core.middleware.front_end.FrontEndMiddleware',
    'django_resaas.saas.core.middleware.tenant.TenantContextMiddleware',

]




ROOT_URLCONF = 'saas.urls'

# ASGI_APPLICATION = "mytech.asgi.application"
WSGI_APPLICATION = 'saas.wsgi.application'

# --------------------------
# Templates
# --------------------------
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# --------------------------
# Banco de dados
# --------------------------
DATABASES = {
    "default": {
        "ENGINE": 'django.db.backends.' + str(os.environ.get("SQL_ENGINE", "sqlite3")),
        "NAME": os.environ.get("SQL_DATABASE", BASE_DIR / "db.sqlite3"),
        "USER": os.environ.get("SQL_USER", "user"),
        "PASSWORD": os.environ.get("SQL_PASSWORD", "password"),
        "HOST": os.environ.get("SQL_HOST", "localhost"),
        "PORT": os.environ.get("SQL_PORT", "5432"),
    }
}

RESAAS_CONTEXT_TTL = 60 * 60
DJANGO_REST_AUTH = {
    'FILE_TOKEN': {
        'KEY': os.environ.get('URL_FILE_KEY'),
        'ENABLE_TEMPORARY': True,
        'TEMP_TTL': 300,
        'ENABLE_PERMANENT': True,
        # internal nginx location that sends the file after the token check
        'X_ACCEL_REDIRECT': os.environ.get('FILE_X_ACCEL_REDIRECT'),
    },
    'CACHE_TIME': os.environ.get('DJANGO_REST_AUTH_CACHE_TIME'),
    'RESAAS_CONTEXT_TTL': 60 * 60,
    'FRONT_END': {
        'REQUIRE_CREDENTIALS':os.environ.get('DJANGO_REST_AUTH_REQUIRE_FRONT_END_CREDENTIALS'),
        'PUBLIC_URL': ['public'],
        'URL_RULES': {
            'admin': ['write'],
            'private': ['readwrite', 'write'],
            'public': ['read', 'readwrite', 'write'],
        }
    },
    'EMAIL_TEMPLATES': {
        'REGISTER_CONFIRM': 'emails/meu_confirmacao.html',
        'PASSWORD_RESET': 'emails/meu_reset.html',
        'GENERIC_RESET': 'emails/meu_generico.html',
    }
}

# --------------------------
# DRF e JWT
# --------------------------


REST_FRAMEWORK = {
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
    ],
    'DEFAULT_PERMISSION_CLASSES': (),
    # RESAAS error contract: {"error": {code?, message, details}} (see CLAUDE.md, "ERRORS AND ALERTS")
    'EXCEPTION_HANDLER': 'django_resaas.saas.core.exceptions.handler.resaas_exception_handler',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'NON_FIELD_ERRORS_KEY': 'error',
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # JWT only (Bearer). Basic (a password on any request: no login
        # throttle, no two-factor), Token (unused: no tokens issued) and
        # Session (an admin cookie authenticating the API) were removed.
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    )
}

# DEBUG only (dev, approved): session login for the DRF browsable API.
# Never enabled in production, where the API is JWT-only.
if DEBUG:
    REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'] += (
        'rest_framework.authentication.SessionAuthentication',
    )

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=4),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    # each refresh returns a new refresh token and blacklists the one used; a
    # rotated token used again ends its session family (session_service)
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
}

# --------------------------
# Password validation
# --------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',},
    # strong password: 12+ characters, upper, lower, digit and symbol (see django_resaas)
    {'NAME': 'django_resaas.saas.core.validators.password.StrongPasswordValidator',},
]

# --------------------------
# Internacionalização e Timezone
# --------------------------
USE_I18N = True
USE_TZ = True

# --------------------------
# Static & Media
# --------------------------
STATIC_URL = "/" + os.environ.get("STATIC_URL", "static") + "/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/" + os.environ.get("MEDIA_URL", "media") + "/"
MEDIA_ROOT = BASE_DIR / "mediafiles"

if  os.environ.get("MEDIASTATIC_PATH"):
    MEDIA_ROOT = os.environ.get("MEDIASTATIC_PATH") +  "/mediafiles"
    STATIC_ROOT = os.environ.get("MEDIASTATIC_PATH") +  "/staticfiles"




OTP_KEY = os.environ.get("OTP_KEY", SECRET_KEY)
# --------------------------
# Email
# --------------------------
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND")
EMAIL_HOST = os.environ.get("EMAIL_HOST")
EMAIL_PORT = 465 if os.environ.get("EMAIL_USE_SSL") else 587
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", False)
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", False)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD")
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

# Google reviews on public sites (site/reviews/): Places API key, server side only
RESAAS_GOOGLE_PLACES_API_KEY = os.environ.get("GOOGLE_PLACES_API_KEY")
