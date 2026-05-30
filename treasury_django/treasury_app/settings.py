"""
Django settings for the treasury liquidity app.

Environment-driven config:
  • APP_ENV ∈ {local, dev, prod} (default: local) selects a YAML file in config/.
  • Env vars (DATABASE_URL, SECRET_KEY, DEBUG, ...) override values from YAML.

For production you'd flip DEBUG off, ship SECRET_KEY via a secret manager,
and configure a real cache backend (Redis) and DB (Postgres).
"""
import os
from pathlib import Path

import dj_database_url
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent

# ── Load environment-specific config ────────────────────────────
APP_ENV = os.environ.get('APP_ENV', 'local')
_config_path = BASE_DIR / 'config' / f'{APP_ENV}.yml'
_config: dict = {}
if _config_path.exists():
    with _config_path.open() as _f:
        _config = yaml.safe_load(_f) or {}


def _bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


SECRET_KEY = (
    os.environ.get('SECRET_KEY')
    or _config.get('secret_key')
    or 'django-insecure-fallback-do-not-use'
)
DEBUG = _bool(os.environ.get('DEBUG'), _config.get('debug', True))
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'rest_framework',
    'liquidity',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'treasury_app.urls'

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
            ],
        },
    },
]

WSGI_APPLICATION = 'treasury_app.wsgi.application'

# ── Database ────────────────────────────────────────────────────
# Precedence: DATABASE_URL env var -> YAML config -> SQLite fallback.
_db_url = os.environ.get('DATABASE_URL') or (_config.get('database') or {}).get('url')
if _db_url:
    DATABASES = {'default': dj_database_url.parse(_db_url, conn_max_age=600)}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.environ.get('DATABASE_PATH', BASE_DIR / 'db.sqlite3'),
        }
    }

# ── Cache ───────────────────────────────────────────────────────
# Redis when CACHE_URL is set (production / Docker Compose); falls back to
# locmem for local dev so nothing else needs to be running.
_cache_url = os.environ.get('CACHE_URL') or (_config.get('cache') or {}).get('url')
if _cache_url:
    CACHES = {
        'default': {
            'BACKEND':  'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _cache_url,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND':  'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'yield-curve-cache',
        }
    }

# ── Celery ──────────────────────────────────────────────────────
# Celery beat handles the daily Treasury refresh so no user request ever
# blocks on an external HTTP call. Without a broker configured, the inline
# fetch in treasury.py is still the fallback - local dev works as before.
CELERY_BROKER_URL     = os.environ.get('CELERY_BROKER_URL')     or (_config.get('celery') or {}).get('broker_url')
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND') or (_config.get('celery') or {}).get('result_backend')
CELERY_TIMEZONE       = 'America/New_York'
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT    = 60
CELERY_TASK_SOFT_TIME_LIMIT = 45

# ── DRF ─────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.BasicAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 50,
}

# ── Auth ────────────────────────────────────────────────────────
LOGIN_URL          = 'login'
LOGIN_REDIRECT_URL = 'liquidity:dashboard'
LOGOUT_REDIRECT_URL = 'login'

# ── Localization ────────────────────────────────────────────────
# Markets run on US Eastern Time. Datetimes are stored as UTC in the
# database (USE_TZ=True) and rendered in this zone in templates.
LANGUAGE_CODE = 'en-us'
TIME_ZONE     = 'America/New_York'
USE_I18N      = True
USE_TZ        = True

STATIC_URL  = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'   # where collectstatic writes; whitenoise serves from here
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        # Compressed + hashed filenames for cache-busting in prod.
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
