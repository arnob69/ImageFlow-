"""
Image Flow settings.

Everything you need to change on a server is an environment variable (see
.env.example and DEPLOY.md). Defaults are meant for local development.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", True)

_DEV_KEY = "dev-only-change-me-imageflow"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", _DEV_KEY)
if not DEBUG and SECRET_KEY == _DEV_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG is off.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*" if DEBUG else "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "studio",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "imageflow_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "studio.context.brand",
            ],
        },
    },
]

WSGI_APPLICATION = "imageflow_project.wsgi.application"

# --- Where files live -------------------------------------------------------
# On a server, point IMAGEFLOW_DATA_DIR at a persistent folder or volume. It holds
# the database, uploaded images and finished exports.
DATA_DIR = Path(os.environ.get("IMAGEFLOW_DATA_DIR", BASE_DIR))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "db.sqlite3",
    }
}

STATIC_URL = "/static/"
STATIC_ROOT = Path(os.environ.get("IMAGEFLOW_STATIC_ROOT", BASE_DIR / "staticfiles"))
MEDIA_URL = "/media/"
MEDIA_ROOT = DATA_DIR / "media"
EXPORTS_URL = "/exports/"
EXPORTS_ROOT = DATA_DIR / "exports"

# --- Redis ------------------------------------------------------------------
# Used for: the cached studio config, export progress, rate limits, the export
# queue and sessions (cached_db keeps the admin login across Redis restarts).
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/1")

if env_bool("USE_REDIS", True):
    CACHES = {
        "default": {
            "BACKEND": "studio.cache.ResilientRedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "imageflow",
            "TIMEOUT": 3600,
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# While developing, fall back to memory if Redis is not running. On a server this
# is off, so a Redis problem shows up loudly instead of breaking exports quietly.
IMAGEFLOW_REDIS_FALLBACK = env_bool("IMAGEFLOW_REDIS_FALLBACK", DEBUG)

SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Uploads: images are checked and shrunk in the view, so keep the request limit sane.
DATA_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# --- Behind a reverse proxy (Caddy, nginx) ------------------------------------
# Turn this on when a proxy sits in front of Django. Then Django trusts the
# proxy's X-Forwarded-For and X-Forwarded-Proto headers, and rate limits count
# each visitor instead of the proxy itself.
IMAGEFLOW_BEHIND_PROXY = env_bool("IMAGEFLOW_BEHIND_PROXY", False)
if IMAGEFLOW_BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Turn on once the site is served over https, so cookies are only sent securely.
IMAGEFLOW_SECURE_COOKIES = env_bool("IMAGEFLOW_SECURE_COOKIES", False)
CSRF_COOKIE_SECURE = IMAGEFLOW_SECURE_COOKIES
SESSION_COOKIE_SECURE = IMAGEFLOW_SECURE_COOKIES

# --- Image Flow limits --------------------------------------------------------
IMAGEFLOW_MAX_UPLOAD_MB = int(os.environ.get("IMAGEFLOW_MAX_UPLOAD_MB", 25))
IMAGEFLOW_MAX_IMAGES = 40
IMAGEFLOW_EXPORT_LIMIT_PER_HOUR = int(os.environ.get("IMAGEFLOW_EXPORT_LIMIT_PER_HOUR", 10))
IMAGEFLOW_UPLOAD_LIMIT_PER_MINUTE = 120

# --- Export -------------------------------------------------------------------
# "thread": render inside the web process (simple, fine for local use).
# "rq": put the job on a Redis queue and let separate worker processes render it.
#       This is what you want on a server. Start a worker with:
#       python manage.py run_export_worker
# "auto": rq when DEBUG is off, thread when DEBUG is on.
IMAGEFLOW_EXPORT_BACKEND = os.environ.get("IMAGEFLOW_EXPORT_BACKEND", "auto")
IMAGEFLOW_EXPORT_QUEUE_MAX = int(os.environ.get("IMAGEFLOW_EXPORT_QUEUE_MAX", 20))

# The worker opens the site in headless Chromium to capture frames, so it needs a
# URL that reaches this app (and your media files). Leave empty for local use.
IMAGEFLOW_RENDER_BASE_URL = os.environ.get("IMAGEFLOW_RENDER_BASE_URL", "")

# Chromium cannot use its sandbox inside most containers. The page it renders is
# our own, and uploads are re-encoded, so running it without the sandbox is fine.
IMAGEFLOW_CHROMIUM_NO_SANDBOX = env_bool("IMAGEFLOW_CHROMIUM_NO_SANDBOX", False)

# Housekeeping (python manage.py cleanup_files)
IMAGEFLOW_KEEP_EXPORTS_DAYS = int(os.environ.get("IMAGEFLOW_KEEP_EXPORTS_DAYS", 2))
IMAGEFLOW_KEEP_UPLOADS_DAYS = int(os.environ.get("IMAGEFLOW_KEEP_UPLOADS_DAYS", 30))
