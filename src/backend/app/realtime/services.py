import logging
from typing import Any
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)


def company_group(company_id: UUID | str) -> str:
    """Single place that builds a company's channel-layer group name."""
    return f"company_{UUID(str(company_id)).hex}"


def _send(company_id: UUID | str, payload: dict[str, Any]) -> None:
    try:
        async_to_sync(get_channel_layer().group_send)(
            company_group(company_id), {"type": "realtime.event", "payload": payload}
        )
    except Exception:
        # A failed push must never break the write that triggered it.
        logger.warning("Real-time push failed for company %s", company_id, exc_info=True)


def notify(company_id: UUID | str, kind: str, **data: Any) -> None:
    """Tell the browsers of a company that something changed (they refetch over REST).
    Sent after the surrounding transaction commits; never raises."""
    transaction.on_commit(lambda: _send(company_id, {"kind": kind, **data}))
