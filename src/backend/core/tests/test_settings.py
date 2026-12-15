import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from django.test import Client, override_settings

from core.env import (
    cache_settings,
    channel_layer_settings,
    cors_allowed_origins,
    mailers_setting,
    security_settings,
)

MANAGE_PY = Path(__file__).resolve().parents[2] / "manage.py"


def make_env(values: dict[str, str] | None = None):
    """Fake decouple ``config``: raw strings from ``values``, cast like decouple does."""
    values = values or {}

    def env(name: str, default: Any = None, cast: Any = None) -> Any:
        raw = values.get(name)
        if raw is None:
            # decouple casts string defaults too (e.g. the empty Csv default).
            return cast(default) if cast and isinstance(default, str) else default
        if cast is bool:
            return raw.lower() == "true"
        return cast(raw) if cast else raw

    return env


def test_security_settings_prod_defaults():
    s = security_settings(False, make_env())
    assert s == {
        "SECURE_SSL_REDIRECT": True,
        "SECURE_HSTS_SECONDS": 31536000,
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": True,
        "SECURE_HSTS_PRELOAD": False,
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "CSRF_TRUSTED_ORIGINS": [],
    }


def test_security_settings_debug_defaults():
    s = security_settings(True, make_env())
    assert s["SECURE_SSL_REDIRECT"] is False
    assert s["SECURE_HSTS_SECONDS"] == 0
    assert s["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is False
    assert s["SESSION_COOKIE_SECURE"] is False
    assert s["CSRF_COOKIE_SECURE"] is False
    assert s["SECURE_HSTS_PRELOAD"] is False


def test_security_settings_env_overrides():
    env = make_env(
        {
            "SECURE_SSL_REDIRECT": "false",
            "SECURE_HSTS_SECONDS": "60",
            "SECURE_HSTS_PRELOAD": "true",
            "CSRF_TRUSTED_ORIGINS": "https://a.example.com,https://b.example.com",
        }
    )
    s = security_settings(False, env)
    assert s["SECURE_SSL_REDIRECT"] is False
    assert s["SECURE_HSTS_SECONDS"] == 60
    assert s["SECURE_HSTS_PRELOAD"] is True
    assert s["CSRF_TRUSTED_ORIGINS"] == ["https://a.example.com", "https://b.example.com"]


def test_mailers_console_when_debug():
    assert mailers_setting(True, make_env()) == {
        "default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}
    }


def test_mailers_smtp_when_not_debug():
    mailers = mailers_setting(False, make_env({"EMAIL_HOST": "smtp.example.com"}))
    assert mailers == {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": "smtp.example.com",
                "port": 587,
                "username": "",
                "password": "",
                "use_tls": True,
            },
        }
    }


def test_mailers_kind_override_and_options():
    env = make_env(
        {
            "EMAIL_BACKEND_KIND": "smtp",
            "EMAIL_PORT": "2525",
            "EMAIL_HOST_USER": "u",
            "EMAIL_HOST_PASSWORD": "p",
            "EMAIL_USE_TLS": "false",
        }
    )
    options = mailers_setting(True, env)["default"]["OPTIONS"]
    assert options["port"] == 2525
    assert options["username"] == "u"
    assert options["password"] == "p"
    assert options["use_tls"] is False
    console = mailers_setting(False, make_env({"EMAIL_BACKEND_KIND": "console"}))
    assert console["default"]["BACKEND"].endswith("console.EmailBackend")


def test_mailers_invalid_kind():
    with pytest.raises(ValueError, match="EMAIL_BACKEND_KIND"):
        mailers_setting(True, make_env({"EMAIL_BACKEND_KIND": "pigeon"}))


@pytest.mark.django_db  # /api/health checks the database
def test_ssl_redirect_exempts_health_only():
    client = Client()
    with override_settings(SECURE_SSL_REDIRECT=True, ALLOWED_HOSTS=["testserver"]):
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/health/live").status_code == 200
        redirected = client.get("/api/users")
        assert redirected.status_code == 301
        assert redirected["Location"].startswith("https://")


def test_check_deploy_passes_with_production_env():
    env = {
        **os.environ,
        "DEBUG": "False",
        "SECRET_KEY": "test-0Zk8vQ2mX7pLr4NtYb9WsHc3JdEf6GaUo1iKxVnCqTz5RyMwBj",
        "ALLOWED_HOSTS": "example.com",
        "CSRF_TRUSTED_ORIGINS": "https://example.com",
        "EMAIL_BACKEND_KIND": "smtp",
        "EMAIL_HOST": "smtp.example.com",
    }
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(MANAGE_PY), "check", "--deploy", "--fail-level", "WARNING"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_cors_origins_default_to_the_dev_frontend_in_debug():
    assert cors_allowed_origins(True, make_env()) == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_cors_origins_default_to_none_in_production():
    assert cors_allowed_origins(False, make_env()) == []


def test_cors_origins_from_env():
    env = make_env({"CORS_ALLOWED_ORIGINS": "https://app.example.com,https://b.example.com"})
    assert cors_allowed_origins(False, env) == ["https://app.example.com", "https://b.example.com"]


def test_cache_is_redis_when_redis_url_is_set():
    env = make_env({"REDIS_URL": "redis://redis:6379/0"})
    assert cache_settings(env) == {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": "redis://redis:6379/0",
        }
    }


def test_cache_is_per_process_memory_without_redis_url():
    assert cache_settings(make_env())["default"]["BACKEND"] == (
        "django.core.cache.backends.locmem.LocMemCache"
    )


def test_channel_layer_is_redis_when_redis_url_is_set():
    env = make_env({"REDIS_URL": "redis://redis:6379/0"})
    assert channel_layer_settings(env) == {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": ["redis://redis:6379/0"]},
        }
    }


def test_channel_layer_is_in_memory_without_redis_url():
    assert channel_layer_settings(make_env()) == {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }
