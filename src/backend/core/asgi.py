"""
ASGI config for core project: HTTP goes to Django, WebSockets to ``app.realtime``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

# Must run before importing anything that touches models.
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from django.urls import path  # noqa: E402

from app.realtime.auth import JWTSubprotocolAuthMiddleware  # noqa: E402
from app.realtime.consumers import CompanyConsumer  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(
            JWTSubprotocolAuthMiddleware(
                URLRouter(
                    [path("ws/companies/<uuid:company_id>/", CompanyConsumer.as_asgi())],
                )
            )
        ),
    }
)
