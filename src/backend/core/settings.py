from datetime import timedelta
from pathlib import Path

from decouple import Csv, config

from core.env import (
    cache_settings,
    channel_layer_settings,
    cors_allowed_origins,
    mailers_setting,
    security_settings,
)

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = config("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = config("DEBUG", cast=bool)

ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())


# Security (production)
# https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/
# Secure by default when DEBUG=False; each value can be overridden through the env.

# The app runs behind a TLS-terminating proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Health probes hit the container over plain HTTP. Django matches the path without
# its leading slash.
SECURE_REDIRECT_EXEMPT = [r"^api/health"]
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
# HSTS preload is a one-way door (browsers ship the list), so it stays opt-in via
# SECURE_HSTS_PRELOAD; silence the deploy check that nags about it.
SILENCED_SYSTEM_CHECKS = ["security.W021"]
_security = security_settings(DEBUG, config)
SECURE_SSL_REDIRECT = _security["SECURE_SSL_REDIRECT"]
SECURE_HSTS_SECONDS = _security["SECURE_HSTS_SECONDS"]
SECURE_HSTS_INCLUDE_SUBDOMAINS = _security["SECURE_HSTS_INCLUDE_SUBDOMAINS"]
SECURE_HSTS_PRELOAD = _security["SECURE_HSTS_PRELOAD"]
SESSION_COOKIE_SECURE = _security["SESSION_COOKIE_SECURE"]
CSRF_COOKIE_SECURE = _security["CSRF_COOKIE_SECURE"]
CSRF_TRUSTED_ORIGINS = _security["CSRF_TRUSTED_ORIGINS"]


# Application definition

INSTALLED_APPS = [
    "daphne",  # first: runserver serves ASGI + WebSockets
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "channels",
    "ninja",
    "ninja_extra",
    "ninja_jwt",
    "ninja_jwt.token_blacklist",
    "corsheaders",
    "pgtrigger",
    "pghistory",
    # Local apps
    "app.accounts",
    "app.companies",
    "app.pipelines",
    "app.tags",
    "app.people",
    "app.corporations",
    "app.deals",
    "app.customfields",
    "app.activities",
    "app.filters",
    "app.realtime",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    # First: CORS headers must be added even to responses other middleware short-circuit.
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("POSTGRES_DB"),
        "USER": config("POSTGRES_USER"),
        "PASSWORD": config("POSTGRES_PASSWORD"),
        "HOST": config("POSTGRES_HOST"),
        "PORT": config("POSTGRES_PORT"),
        "CONN_MAX_AGE": 60,
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = "pt-BR"

TIME_ZONE = "America/Sao_Paulo"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = mailers_setting(DEBUG, config)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="CRM <noreply@example.com>")


# Django Ninja Extra
# Endpoints use api.pagination.paginated(); these are the library-wide defaults.

NINJA_EXTRA = {
    "PAGINATION_CLASS": "ninja_extra.pagination.PageNumberPaginationExtra",
    "PAGINATION_PER_PAGE": 20,
    # Trusted reverse proxies in front of the app (see "Cache and throttling" below).
    "NUM_PROXIES": config("THROTTLE_NUM_PROXIES", default=0, cast=int),
}


# JWT (django-ninja-jwt)
# Short-lived access tokens; refresh tokens rotate and are blacklisted after use.

NINJA_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=config("JWT_ACCESS_MINUTES", default=15, cast=int)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=config("JWT_REFRESH_DAYS", default=7, cast=int)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}


# Cache and throttling
# Throttling (api/throttling.py) counts requests in Django's cache.
# LocMemCache is PER PROCESS: with N gunicorn workers the effective limit is N times the
# configured rate. TODO: switch to a shared cache (Redis or DB) before scaling out.

# Redis when REDIS_URL is set (needed with several workers/instances); memory otherwise.
CACHES = cache_settings(config)

ASGI_APPLICATION = "core.asgi.application"
# Redis when REDIS_URL is set (needed with several workers/instances); in memory otherwise.
CHANNEL_LAYERS = channel_layer_settings(config)

# Rates are "<count>/<period>" (s, m, h, d), keyed by client IP.
THROTTLE_LOGIN = config("THROTTLE_LOGIN", default="10/min")  # token pair + refresh
THROTTLE_SIGNUP = config("THROTTLE_SIGNUP", default="5/hour")  # POST /api/users

# Client IP: NUM_PROXIES (NINJA_EXTRA, env THROTTLE_NUM_PROXIES) is how many trusted reverse
# proxies sit in front of the app. 0 (default) uses REMOTE_ADDR and ignores X-Forwarded-For,
# which clients can spoof. Behind a proxy, REMOTE_ADDR is the proxy itself, so set it to the
# proxy count or every client shares one bucket.


# CORS (django-cors-headers)
# The SPA (src/frontend) calls the API from another origin. Auth is a Bearer token, not
# cookies, so credentials stay disallowed. Only /api/ is exposed; the admin is not.

CORS_ALLOWED_ORIGINS = cors_allowed_origins(DEBUG, config)
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_CREDENTIALS = False
