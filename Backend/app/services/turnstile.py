"""Server-side Cloudflare Turnstile verification.

The public site key is front-end configuration; only the secret key reaches
FastAPI. A failed token is a client error; a network or configuration failure
is a dependency outage, so the enquiry route returns the direct-email fallback
instead of accepting unverified personal data.
"""

from __future__ import annotations

from typing import Protocol

import httpx

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TURNSTILE_TIMEOUT_SECONDS = 5


class TurnstileUnavailable(Exception):
    """Verification could not run; the message is never returned to clients."""


class TurnstileVerifier(Protocol):
    async def verify(self, token: str, remote_ip: str | None = None) -> bool: ...


class UnavailableTurnstileVerifier:
    """Used when the secret is missing; fails closed without leaking why."""

    async def verify(self, token: str, remote_ip: str | None = None) -> bool:
        raise TurnstileUnavailable("turnstile is not configured")


class CloudflareTurnstileVerifier:
    def __init__(
        self,
        *,
        secret_key: str,
        timeout: float = TURNSTILE_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._secret_key = secret_key
        self._timeout = timeout
        self._client = client

    async def verify(self, token: str, remote_ip: str | None = None) -> bool:
        data = {"secret": self._secret_key, "response": token}
        if remote_ip:
            data["remoteip"] = remote_ip
        try:
            if self._client is not None:
                response = await self._client.post(
                    TURNSTILE_VERIFY_URL, data=data, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(TURNSTILE_VERIFY_URL, data=data)
        except httpx.HTTPError as exc:
            raise TurnstileUnavailable("turnstile request failed") from exc
        if response.is_error:
            raise TurnstileUnavailable("turnstile returned an error")
        try:
            payload = response.json()
        except ValueError as exc:
            raise TurnstileUnavailable("turnstile returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise TurnstileUnavailable("turnstile returned an unexpected shape")
        return payload.get("success") is True
