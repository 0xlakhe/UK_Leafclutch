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

# Siteverify reports token failures and server-side misconfiguration in the
# same JSON shape. Only these codes mean the visitor's token failed; anything
# else fails closed as an unavailable dependency so a broken secret or an
# internal error never reaches the visitor as "invalid token".
_CLIENT_ERROR_CODES = frozenset(
    {"invalid-input-response", "missing-input-response", "timeout-or-duplicate"}
)
_UNAVAILABLE_ERROR_CODES = frozenset(
    {"invalid-input-secret", "missing-input-secret", "bad-request", "internal-error"}
)


def _error_codes(payload: dict) -> set[str]:
    codes = payload.get("error-codes")
    if not isinstance(codes, list):
        return set()
    return {code for code in codes if isinstance(code, str)}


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
        try:
            payload = response.json()
        except ValueError as exc:
            raise TurnstileUnavailable("turnstile returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise TurnstileUnavailable("turnstile returned an unexpected shape")
        codes = _error_codes(payload)
        if response.status_code >= 500:
            raise TurnstileUnavailable("turnstile returned an error")
        if response.is_error:
            # A 4xx with a token error (for example an expired token) is a
            # client failure. A bad or missing secret, or an unknown 4xx, is a
            # configuration problem and must stay a dependency outage.
            if codes & _CLIENT_ERROR_CODES and not codes & _UNAVAILABLE_ERROR_CODES:
                return False
            raise TurnstileUnavailable("turnstile returned an error")
        if payload.get("success") is True:
            return True
        if codes & _UNAVAILABLE_ERROR_CODES:
            raise TurnstileUnavailable("turnstile reported an internal error")
        return False
