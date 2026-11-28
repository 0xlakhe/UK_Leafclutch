"""Injectable Supabase Admin API client.

Supabase Auth owns credentials. This client creates confirmed staff users and
removes a just-created user when the profile insert fails. It sends the secret
key on the ``apikey`` header only; the admin JWT is not the browser key.
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol

import httpx

ADMIN_TIMEOUT_SECONDS = 30


class SupabaseAdminError(Exception):
    """The Admin API failed; the message is safe to classify, never to return."""


class SupabaseUserExistsError(SupabaseAdminError):
    """Supabase already has an account for this email."""


class SupabaseAdminClient(Protocol):
    async def create_user(self, email: str, password: str) -> uuid.UUID: ...

    async def delete_user(self, user_id: uuid.UUID) -> None: ...


class HttpSupabaseAdminClient:
    def __init__(
        self,
        *,
        base_url: str,
        secret_key: str,
        timeout: float = ADMIN_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret_key = secret_key
        self._timeout = timeout
        self._client = client

    def headers(self) -> dict[str, str]:
        # The secret key is the project API key; no bearer token is needed.
        return {"apikey": self._secret_key, "Content-Type": "application/json"}

    async def create_user(self, email: str, password: str) -> uuid.UUID:
        response = await self._post(
            "/auth/v1/admin/users",
            {"email": email, "password": password, "email_confirm": True},
        )
        if response.is_error:
            payload = _safe_payload(response)
            if response.status_code in {409, 422} and _looks_like_existing(payload):
                raise SupabaseUserExistsError("supabase user exists")
            raise SupabaseAdminError("supabase admin create failed")
        try:
            return uuid.UUID(str(_safe_payload(response)["id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise SupabaseAdminError("supabase admin create failed") from exc

    async def delete_user(self, user_id: uuid.UUID) -> None:
        response = await self._request(
            "DELETE", f"/auth/v1/admin/users/{user_id}"
        )
        if response.is_error:
            raise SupabaseAdminError("supabase admin delete failed")

    async def _post(self, path: str, json: dict[str, Any]) -> httpx.Response:
        return await self._request("POST", path, json=json)

    async def _request(
        self, method: str, path: str, *, json: dict[str, Any] | None = None
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        try:
            if self._client is not None:
                return await self._client.request(
                    method, url, headers=self.headers(), json=json
                )
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                return await client.request(
                    method, url, headers=self.headers(), json=json
                )
        except httpx.HTTPError as exc:
            raise SupabaseAdminError("supabase admin unavailable") from exc


def _safe_payload(response: httpx.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _looks_like_existing(payload: dict[str, Any]) -> bool:
    text = " ".join(
        str(payload.get(key, "")) for key in ("code", "error_code", "msg", "message")
    ).lower()
    return "exist" in text or "already" in text or "registered" in text
