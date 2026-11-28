"""The Admin API client sends the secret on ``apikey`` only and is injectable."""

import json
import uuid

import httpx
import pytest

from app.services.supabase_admin import (
    HttpSupabaseAdminClient,
    SupabaseAdminError,
    SupabaseUserExistsError,
)

BASE = "https://test-project.supabase.co"
SECRET = "sb_secret_test"


def _client(handler) -> tuple[HttpSupabaseAdminClient, httpx.AsyncClient]:
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(transport=transport)
    return (
        HttpSupabaseAdminClient(
            base_url=BASE, secret_key=SECRET, client=http
        ),
        http,
    )


async def test_create_user_uses_apikey_only_and_confirms_email() -> None:
    created = uuid.uuid4()
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(201, json={"id": str(created)})

    client, http = _client(handler)
    user_id = await client.create_user("invitee@example.org", "a-long-enough-password")

    assert user_id == created
    [request] = captured
    assert request.method == "POST"
    assert request.url.path == "/auth/v1/admin/users"
    assert request.headers["apikey"] == SECRET
    assert "authorization" not in request.headers
    assert request.headers["content-type"] == "application/json"
    body = json.loads(request.content)
    assert body == {
        "email": "invitee@example.org",
        "password": "a-long-enough-password",
        "email_confirm": True,
    }
    await http.aclose()


async def test_delete_user_targets_the_admin_user_path() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={})

    client, http = _client(handler)
    user_id = uuid.uuid4()
    await client.delete_user(user_id)

    [request] = captured
    assert request.method == "DELETE"
    assert request.url.path == f"/auth/v1/admin/users/{user_id}"
    assert request.headers["apikey"] == SECRET
    assert "authorization" not in request.headers
    await http.aclose()


async def test_existing_supabase_user_is_classified() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"code": "email_exists", "msg": "A user with this email exists"},
        )

    client, http = _client(handler)
    with pytest.raises(SupabaseUserExistsError):
        await client.create_user("invitee@example.org", "a-long-enough-password")
    await http.aclose()


async def test_admin_failures_are_safe() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "boom"})

    client, http = _client(handler)
    with pytest.raises(SupabaseAdminError):
        await client.create_user("invitee@example.org", "a-long-enough-password")
    await http.aclose()


async def test_network_failure_is_safe() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("unreachable", request=request)

    client, http = _client(handler)
    with pytest.raises(SupabaseAdminError):
        await client.create_user("invitee@example.org", "a-long-enough-password")
    await http.aclose()
