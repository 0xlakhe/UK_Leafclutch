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


async def test_ban_and_unban_use_apikey_and_go_durations() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={})

    client, http = _client(handler)
    user_id = uuid.uuid4()
    await client.ban_user(user_id)
    await client.unban_user(user_id)

    assert [request.method for request in captured] == ["PUT", "PUT"]
    for request in captured:
        assert request.url.path == f"/auth/v1/admin/users/{user_id}"
        assert request.headers["apikey"] == SECRET
        assert "authorization" not in request.headers
    assert json.loads(captured[0].content) == {"ban_duration": "876000h"}
    assert json.loads(captured[1].content) == {"ban_duration": "none"}
    await http.aclose()


async def test_recovery_link_is_generated_not_emailed() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "action_link": "https://test/auth/v1/verify?token=abc&type=recovery",
                "email_otp": "123456",
            },
        )

    client, http = _client(handler)
    link = await client.generate_recovery_link(
        "staff@example.org", "https://site.example/admin/reset-password"
    )

    assert link == "https://test/auth/v1/verify?token=abc&type=recovery"
    [request] = captured
    assert request.method == "POST"
    assert request.url.path == "/auth/v1/admin/generate_link"
    assert request.headers["apikey"] == SECRET
    assert "authorization" not in request.headers
    assert json.loads(request.content) == {
        "type": "recovery",
        "email": "staff@example.org",
        "redirect_to": "https://site.example/admin/reset-password",
    }
    await http.aclose()


async def test_recovery_link_failure_is_safe() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "User not found"})

    client, http = _client(handler)
    with pytest.raises(SupabaseAdminError):
        await client.generate_recovery_link(
            "missing@example.org", "https://site.example/admin/reset-password"
        )
    await http.aclose()


async def test_totp_factors_are_listed_and_filtered() -> None:
    captured: list[httpx.Request] = []
    totp_id = uuid.uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json=[
                {"id": str(totp_id), "factor_type": "totp", "status": "verified"},
                {"id": str(uuid.uuid4()), "factor_type": "phone"},
            ],
        )

    client, http = _client(handler)
    user_id = uuid.uuid4()
    factors = await client.list_totp_factors(user_id)

    assert factors == [totp_id]
    [request] = captured
    assert request.method == "GET"
    assert request.url.path == f"/auth/v1/admin/users/{user_id}/factors"
    assert request.headers["apikey"] == SECRET
    await http.aclose()


async def test_factor_delete_targets_the_admin_user_path() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={})

    client, http = _client(handler)
    user_id = uuid.uuid4()
    factor_id = uuid.uuid4()
    await client.delete_factor(user_id, factor_id)

    [request] = captured
    assert request.method == "DELETE"
    assert request.url.path == (
        f"/auth/v1/admin/users/{user_id}/factors/{factor_id}"
    )
    assert request.headers["apikey"] == SECRET
    assert "authorization" not in request.headers
    await http.aclose()


async def test_factor_failure_is_safe() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "boom"})

    client, http = _client(handler)
    with pytest.raises(SupabaseAdminError):
        await client.list_totp_factors(uuid.uuid4())
    await http.aclose()
