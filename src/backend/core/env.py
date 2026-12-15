"""Environment-derived settings, kept pure so they can be unit-tested.

``env`` is a python-decouple style callable: ``env(name, default=..., cast=...)``.
"""

from collections.abc import Callable
from typing import Any

from decouple import Csv

Env = Callable[..., Any]


def security_settings(debug: bool, env: Env) -> dict[str, Any]:
    """HTTPS/cookie/HSTS settings: secure by default when ``debug`` is False."""
    return {
        "SECURE_SSL_REDIRECT": env("SECURE_SSL_REDIRECT", default=not debug, cast=bool),
        "SECURE_HSTS_SECONDS": env(
            "SECURE_HSTS_SECONDS", default=0 if debug else 31536000, cast=int
        ),
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": env(
            "SECURE_HSTS_INCLUDE_SUBDOMAINS", default=not debug, cast=bool
        ),
        "SECURE_HSTS_PRELOAD": env("SECURE_HSTS_PRELOAD", default=False, cast=bool),
        "SESSION_COOKIE_SECURE": env("SESSION_COOKIE_SECURE", default=not debug, cast=bool),
        "CSRF_COOKIE_SECURE": env("CSRF_COOKIE_SECURE", default=not debug, cast=bool),
        "CSRF_TRUSTED_ORIGINS": env("CSRF_TRUSTED_ORIGINS", default="", cast=Csv()),
    }


def mailers_setting(debug: bool, env: Env) -> dict[str, dict[str, Any]]:
    """``MAILERS`` setting: console in dev, SMTP in production (override with the env)."""
    kind = env("EMAIL_BACKEND_KIND", default="console" if debug else "smtp")
    if kind == "console":
        return {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
    if kind != "smtp":
        raise ValueError(f"EMAIL_BACKEND_KIND must be 'console' or 'smtp', got {kind!r}")
    return {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("EMAIL_HOST", default="localhost"),
                "port": env("EMAIL_PORT", default=587, cast=int),
                "username": env("EMAIL_HOST_USER", default=""),
                "password": env("EMAIL_HOST_PASSWORD", default=""),
                "use_tls": env("EMAIL_USE_TLS", default=True, cast=bool),
            },
        },
    }


def cache_settings(env: Env) -> dict[str, dict[str, Any]]:
    """``CACHES``: Redis when ``REDIS_URL`` is set (shared by every worker and instance,
    so throttling counts per client across the whole app), else per-process memory."""
    url = env("REDIS_URL", default="")
    if url:
        return {
            "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": url}
        }
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "crm-default",
        }
    }


def channel_layer_settings(env: Env) -> dict[str, dict[str, Any]]:
    """``CHANNEL_LAYERS``: Redis when ``REDIS_URL`` is set (events cross processes and
    instances), else in memory (tests, single process)."""
    url = env("REDIS_URL", default="")
    if url:
        return {
            "default": {
                "BACKEND": "channels_redis.core.RedisChannelLayer",
                "CONFIG": {"hosts": [url]},
            }
        }
    return {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


DEV_FRONTEND_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


def cors_allowed_origins(debug: bool, env: Env) -> list[str]:
    """Origins allowed to call the API: the local Nuxt dev server in development,
    nothing in production unless ``CORS_ALLOWED_ORIGINS`` lists them."""
    default = DEV_FRONTEND_ORIGINS if debug else ""
    return list(env("CORS_ALLOWED_ORIGINS", default=default, cast=Csv()))
