"""WebSocket auth. Browsers can't set headers on a WebSocket, and a token in the URL
ends up in server and proxy logs, so the access JWT travels as a subprotocol:
``new WebSocket(url, ["bearer", token])``. The consumer answers with ``bearer``.
Validation is the API's own (signature, expiry, user exists and is active); any
failure leaves the user anonymous."""

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from ninja_jwt.authentication import JWTBaseAuthentication
from ninja_jwt.exceptions import AuthenticationFailed, TokenError

SUBPROTOCOL = "bearer"


@database_sync_to_async
def get_user_from_token(token: str):
    auth = JWTBaseAuthentication()
    try:
        return auth.get_user(auth.get_validated_token(token))
    except (AuthenticationFailed, TokenError):
        return AnonymousUser()


def token_from_subprotocols(subprotocols: list[str]) -> str:
    """The value right after ``bearer`` in the requested subprotocols, or ''."""
    if SUBPROTOCOL in subprotocols[:-1]:
        return subprotocols[subprotocols.index(SUBPROTOCOL) + 1]
    return ""


class JWTSubprotocolAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        token = token_from_subprotocols(scope.get("subprotocols") or [])
        user = await get_user_from_token(token) if token else AnonymousUser()
        return await super().__call__({**scope, "user": user}, receive, send)
