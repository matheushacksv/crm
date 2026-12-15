import logging
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.db import transaction
from ninja_jwt.tokens import AccessToken

from app.companies.models import Company
from app.realtime.auth import token_from_subprotocols
from app.realtime.services import company_group, notify
from core.asgi import application

pytestmark = pytest.mark.django_db(transaction=True)


def connect(
    company_id, token: str | None, origin: bytes = b"http://localhost"
) -> WebsocketCommunicator:
    return WebsocketCommunicator(
        application,
        f"/ws/companies/{company_id}/",
        headers=[(b"origin", origin)],
        subprotocols=["bearer", token] if token is not None else [],
    )


def token_for(user) -> str:
    return str(AccessToken.for_user(user))


@pytest.fixture
def member(make_user, company, make_membership):
    user = make_user("member@example.com")
    make_membership(user, company)
    return user


async def test_member_receives_events_of_own_company(member, company):
    ws = connect(company.id, token_for(member))
    connected, subprotocol = await ws.connect()
    assert connected
    assert subprotocol == "bearer"
    await sync_to_async(notify)(company.id, "deal.updated", deal_id=7)
    assert await ws.receive_json_from() == {"kind": "deal.updated", "deal_id": 7}
    await ws.disconnect()


async def test_other_company_does_not_receive(member, company, make_user, make_membership):
    other = await sync_to_async(Company.objects.create)(name="Other")
    ws = connect(company.id, token_for(member))
    assert (await ws.connect())[0]
    await sync_to_async(notify)(other.id, "deal.updated")
    assert await ws.receive_nothing()
    await ws.disconnect()


async def test_client_messages_are_ignored(member, company):
    ws = connect(company.id, token_for(member))
    assert (await ws.connect())[0]
    await ws.send_json_to({"hello": "world"})
    assert await ws.receive_nothing()
    await ws.disconnect()


async def test_no_token_is_refused(member, company):
    assert not (await connect(company.id, None).connect())[0]


async def test_bad_token_is_refused(member, company):
    assert not (await connect(company.id, "garbage").connect())[0]


async def test_expired_token_is_refused(member, company):
    token = AccessToken.for_user(member)
    token.set_exp(lifetime=-timedelta(seconds=1))
    assert not (await connect(company.id, str(token)).connect())[0]


async def test_inactive_user_is_refused(member, company):
    member.is_active = False
    await sync_to_async(member.save)()
    assert not (await connect(company.id, token_for(member)).connect())[0]


async def test_non_member_is_refused(make_user, company):
    outsider = await sync_to_async(make_user)("outsider@example.com")
    assert not (await connect(company.id, token_for(outsider)).connect())[0]


async def test_unknown_company_is_refused(member):
    assert not (await connect(uuid4(), token_for(member)).connect())[0]


async def test_inactive_company_is_refused(member, company):
    company.is_active = False
    await sync_to_async(company.save)()
    assert not (await connect(company.id, token_for(member)).connect())[0]


async def test_disallowed_origin_is_refused(member, company):
    assert not (await connect(company.id, token_for(member), b"http://evil.example").connect())[0]


async def test_token_in_the_query_string_is_not_accepted(member, company):
    ws = WebsocketCommunicator(
        application,
        f"/ws/companies/{company.id}/?token={token_for(member)}",
        headers=[(b"origin", b"http://localhost")],
    )
    assert not (await ws.connect())[0]


def test_notify_waits_for_commit():
    with patch("app.realtime.services.get_channel_layer") as layer:
        with transaction.atomic():
            notify(uuid4(), "x")
            layer.assert_not_called()
        layer.assert_called_once()


def test_notify_swallows_channel_layer_errors(caplog):
    company_id = uuid4()
    with patch("app.realtime.services.get_channel_layer") as layer:
        layer.return_value.group_send.side_effect = ConnectionError("redis down")
        with caplog.at_level(logging.WARNING):
            notify(company_id, "x")
    assert "Real-time push failed" in caplog.text


def test_token_from_subprotocols():
    assert token_from_subprotocols(["bearer", "abc"]) == "abc"
    assert token_from_subprotocols(["x", "bearer", "abc"]) == "abc"
    assert token_from_subprotocols(["bearer"]) == ""
    assert token_from_subprotocols(["abc"]) == ""
    assert token_from_subprotocols([]) == ""


def test_company_group_is_stable_for_str_and_uuid():
    cid = uuid4()
    assert company_group(cid) == company_group(str(cid)) == f"company_{cid.hex}"
