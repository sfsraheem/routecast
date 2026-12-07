"""Django settings for Routecast.

All configuration comes from environment variables (twelve-factor). A local
``backend/.env`` file is read when present; see ``.env.example``.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
if (BASE_DIR / ".env").exists():
    environ.Env.read_env(BASE_DIR / ".env")

# ---------------------------------------------------------------- core
# The default key is deliberately prefixed "django-insecure-" so that
# `manage.py check --deploy` flags it if it ever reaches production.
SECRET_KEY = env("DJANGO_SECRET_KEY", default="django-insecure-local-dev-only")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
# On Vercel (which sets VERCEL=1), accept any *.vercel.app hostname: production,
# preview and renamed-project domains all work without a host list. Vercel only
# routes this project's own domains to this function, so the wildcard is safe.
# A custom domain still goes in DJANGO_ALLOWED_HOSTS.
if env("VERCEL", default=""):
    ALLOWED_HOSTS.append(".vercel.app")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "routecast",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    # The API is cookie-less (no sessions or auth), so CSRF and framing protection
    # are defence in depth here, e.g. for the browsable docs.
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

DATABASES = {
    "default": env.db(
        "DATABASE_URL", default="postgres://routecast:routecast@localhost:5433/routecast"
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Serverless deployments reach Postgres through a transaction-mode pooler (e.g.
# Neon's "-pooler" host), which cannot hold server-side cursors across queries.
# The app never streams querysets, so disabling them costs nothing anywhere.
DISABLE_SERVER_SIDE_CURSORS = True

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------- HTTPS / headers
# Secure by default whenever DEBUG is off; each switch can be overridden by env,
# e.g. DJANGO_SECURE_SSL_REDIRECT=false for a local stack without TLS.
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=not DEBUG)
SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]  # load-balancer probes over plain HTTP
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # TLS ends at the proxy
SECURE_HSTS_SECONDS = env.int("DJANGO_HSTS_SECONDS", default=0 if DEBUG else 2_592_000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", default=False)
SECURE_HSTS_PRELOAD = env.bool("DJANGO_HSTS_PRELOAD", default=False)
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
X_FRAME_OPTIONS = "DENY"
# Subdomain coverage and browser preloading are commitments for the whole domain
# (preload is very hard to undo), so they are opt-in via the env vars above
# rather than defaults; silence only those two deploy warnings.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# ---------------------------------------------------------------- CORS
CORS_ALLOWED_ORIGINS: list[str] = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:5173", "http://127.0.0.1:5173"]
)

# ---------------------------------------------------------------- DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "routecast.api.exceptions.problem_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "trip_plan": env("THROTTLE_TRIP_PLAN", default="20/min"),
        "geocode": env("THROTTLE_GEOCODE", default="120/min"),
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Routecast API",
    "DESCRIPTION": "Weather-aware truck route recommendations.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "RiskLevelEnum": "routecast.api.serializers.LEVEL_CHOICES",
        "HazardLevelEnum": "routecast.api.serializers.FACTOR_CHOICES",
        "HazardEnum": "routecast.api.serializers.HAZARD_CHOICES",
    },
}

# ---------------------------------------------------------------- Routecast
TOMTOM_API_KEY: str = env("TOMTOM_API_KEY", default="")
TOMTOM_BASE_URL: str = env("TOMTOM_BASE_URL", default="https://api.tomtom.com")
OPEN_METEO_BASE_URL: str = env("OPEN_METEO_BASE_URL", default="https://api.open-meteo.com")
HTTP_TIMEOUT_SECONDS: float = env.float("HTTP_TIMEOUT_SECONDS", default=15.0)
FORECAST_CACHE_TTL_MINUTES: int = env.int("FORECAST_CACHE_TTL_MINUTES", default=60)
# Routing providers expect gross vehicle weight; the driver enters cargo weight.
TRUCK_TARE_WEIGHT_LB: int = env.int("TRUCK_TARE_WEIGHT_LB", default=35_000)
# Heatmap corridor: half-width and point budget (each point is one weather lookup).
HEATMAP_BUFFER_MI: float = env.float("HEATMAP_BUFFER_MI", default=30.0)
HEATMAP_MAX_POINTS: int = env.int("HEATMAP_MAX_POINTS", default=300)

# ---------------------------------------------------------------- logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    # httpx logs full request URLs at INFO, and TomTom's API key is a query
    # parameter. Keep these loggers at WARNING so keys never reach the logs.
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
