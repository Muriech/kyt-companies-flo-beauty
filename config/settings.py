"""FLO Beauty settings. Everything secret comes from environment variables (.env)."""
import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return str(env(name, str(default))).lower() in ("1", "true", "yes", "on")


DEBUG = env_bool("DEBUG", False)
TURNSTILE_SITE_KEY = env("TURNSTILE_SITE_KEY", "")
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", "")
SECRET_KEY = env("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"
    else:
        raise ImproperlyConfigured("SECRET_KEY is not set. Add it to your .env file.")
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
TRUSTED_PROXY_IPS = [ip.strip() for ip in env("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
FLO_SALON_HOST = env("FLO_SALON_HOST", "flosalon.flo.test")
FLO_SALON_PUBLIC_URL = env(
    "FLO_SALON_PUBLIC_URL", "http://flosalon.flo.test:8000"
).rstrip("/")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.inventory",
    "apps.orders",
    "apps.riders",
    "apps.payments",
    "apps.customers",
    "apps.dashboard",
    "apps.assistant",
    "apps.ambassadors",
    "apps.salon.apps.SalonConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "apps.core.host_middleware.SalonSubdomainURLConfMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.StaffSessionMiddleware",
    "apps.ambassadors.middleware.ReferralMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "apps.core.context_processors.site",
    ]},
}]

# ---- Database: PostgreSQL only in production -------------------------------
_db_url = env("DATABASE_URL") or "postgres://{u}:{p}@{h}:{port}/{n}".format(
    u=env("POSTGRES_USER", "flo"), p=env("POSTGRES_PASSWORD", "flo"),
    h=env("POSTGRES_HOST", "localhost"), port=env("POSTGRES_PORT", "5432"), n=env("POSTGRES_DB", "flo_beauty"))
DATABASES = {"default": dj_database_url.parse(_db_url, conn_max_age=60)}
if not DEBUG and "postgres" not in DATABASES["default"]["ENGINE"]:
    raise ImproperlyConfigured("Production requires PostgreSQL. Check DATABASE_URL.")

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.EmailOrPhoneBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email", "full_name", "phone")},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher", "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher"]
LOGIN_URL = "/account/login/"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# ---- Cache / Redis ---------------------------------------------------------
REDIS_URL = env("REDIS_URL", "")
if not DEBUG and not REDIS_URL:
    raise ImproperlyConfigured(
        "Production requires REDIS_URL. Configure Redis before starting the application."
    )

if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django_redis.cache.RedisCache", "LOCATION": REDIS_URL,
                          "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"}}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# ---- Sessions & security ---------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # customers: 14 days. Staff are cut off sooner by StaffSessionMiddleware.
CSRF_COOKIE_HTTPONLY = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

STAFF_SESSION_MAX_SECONDS = 60 * 60       # absolute limit: 60 minutes
STAFF_IDLE_TIMEOUT_SECONDS = 29 * 60       # inactivity limit: 29 minutes
STAFF_IDLE_WARNING_SECONDS = 2 * 60       # warn 2 minutes before idle logout
PASSWORD_RESET_TIMEOUT = 3600  # customer reset links last 1 hour
OTP_EXPIRY_SECONDS = 5 * 60
OTP_MAX_ATTEMPTS = 4
OTP_MAX_RESENDS = 3

OTP_ISSUE_WINDOW_SECONDS = 15 * 60
OTP_MAX_ISSUES = 4

# ---- Email -----------------------------------------------------------------
if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"  # prints emails in the log (dev only)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", env("EMAIL_HOST_USER", "") or "no-reply@TyKCompanies.co.ke")
SITE_URL = env("SITE_URL", "http://localhost:8000")

# ---- Integrations (all optional until configured) ----------------------------
MPESA = {
    "ENVIRONMENT": env("MPESA_ENVIRONMENT", "sandbox"),
    "CONSUMER_KEY": env("MPESA_CONSUMER_KEY", ""),
    "CONSUMER_SECRET": env("MPESA_CONSUMER_SECRET", ""),
    "SHORTCODE": env("MPESA_SHORTCODE", ""),
    "PASSKEY": env("MPESA_PASSKEY", ""),
    "CALLBACK_URL": env("MPESA_CALLBACK_URL", ""),   # public https URL ending in /payments/mpesa/callback/<secret>/
    "CALLBACK_SECRET": env("MPESA_CALLBACK_SECRET", ""),
    "TRANSACTION_TYPE": env("MPESA_TRANSACTION_TYPE", "CustomerPayBillOnline"),  # use CustomerBuyGoodsOnline for a Till
}
GOOGLE_MAPS_API_KEY = env("GOOGLE_MAPS_API_KEY", "")              # server key for Routes API
GOOGLE_MAPS_BROWSER_KEY = env("GOOGLE_MAPS_BROWSER_KEY", "")      # separate, referrer-restricted key for the website map
AI_API_KEY = env("AI_API_KEY", "")
AI_MODEL = env("AI_MODEL", "claude-sonnet-5-5")
AI_API_URL = env("AI_API_URL", "https://api.anthropic.com/v1/messages")

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL   # without Redis, background tasks run inline so nothing breaks
CELERY_TASK_SERIALIZER = "json"
CELERY_BEAT_SCHEDULE = {
    "expire-unpaid-orders": {"task": "apps.orders.tasks.expire_unpaid_orders_task", "schedule": 300},
    "reconcile-payments": {"task": "apps.payments.tasks.reconcile_pending_task", "schedule": 300},
}

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
TESTING = "test" in sys.argv
