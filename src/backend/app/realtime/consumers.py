from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from app.common.exceptions import NotFound
from app.companies.services import get_membership
from app.realtime.auth import SUBPROTOCOL
from app.realtime.services import company_group


@database_sync_to_async
def is_active_member(user, company_id) -> bool:
    try:
        get_membership(user, company_id)
    except NotFound:
        return False
    return True


class CompanyConsumer(AsyncJsonWebsocketConsumer):
    """Server -> client only: pushes the events ``notify`` sends to the company's group."""

    group: str | None = None

    async def connect(self) -> None:
        user = self.scope["user"]
        company_id = self.scope["url_route"]["kwargs"]["company_id"]
        if not user.is_authenticated or not await is_active_member(user, company_id):
            await self.close()
            return
        self.group = company_group(company_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept(subprotocol=SUBPROTOCOL)  # the browser requires the echo

    async def disconnect(self, code: int) -> None:
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content: Any, **kwargs: Any) -> None:
        """Clients never send anything meaningful: ignore it."""

    async def realtime_event(self, event: dict[str, Any]) -> None:
        await self.send_json(event["payload"])
