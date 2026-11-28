"""Supabase access-token verification against an ES256 JWKS.

The verifier never trusts user-editable claims. It validates the signature,
issuer, audience, expiry and the claims the session response needs, then the
service layer resolves the profile by ``sub``.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

import httpx
import jwt

REQUIRED_CLAIMS = ("sub", "email", "aal", "session_id", "iss", "aud", "iat", "exp")
ALLOWED_ALGORITHMS = ("ES256",)
JWKS_CACHE_SECONDS = 600
CLOCK_LEEWAY_SECONDS = 30
JWKS_TIMEOUT_SECONDS = 10

Aal = Literal["aal1", "aal2"]


class TokenVerificationError(Exception):
    """The bearer token is missing, malformed, wrongly issued or expired."""


class JwksUnavailableError(Exception):
    """The signing-key endpoint could not be reached or returned no usable set."""


@dataclass(frozen=True)
class VerifiedToken:
    sub: uuid.UUID
    email: str
    aal: Aal
    session_id: uuid.UUID
    issued_at: datetime
    expires_at: datetime
    claims: Mapping[str, Any]


class JwksProvider(Protocol):
    async def get_key(self, kid: str) -> Any | None: ...


class StaticJwksProvider:
    """In-process key set used by tests and by an injected app configuration."""

    def __init__(self, keys: Mapping[str, Any]) -> None:
        self._keys = dict(keys)

    async def get_key(self, kid: str) -> Any | None:
        return self._keys.get(kid)


class RemoteJwksProvider:
    """Fetch and cache Supabase's JWKS within the documented rotation window."""

    def __init__(
        self,
        url: str,
        *,
        client: httpx.AsyncClient | None = None,
        cache_seconds: int = JWKS_CACHE_SECONDS,
    ) -> None:
        self._url = url
        self._client = client
        self._cache_seconds = cache_seconds
        self._keys: dict[str, Any] | None = None
        self._expires_at = 0.0
        self._last_forced_refresh: float | None = None
        self._min_forced_refresh_seconds = 10.0
        self._lock = asyncio.Lock()

    async def get_key(self, kid: str) -> Any | None:
        if self._keys is None or time.monotonic() >= self._expires_at:
            await self._refresh()
        key = (self._keys or {}).get(kid)
        if key is None:
            # A key may have rotated between cache windows; refresh once.
            await self._refresh(force=True)
            key = (self._keys or {}).get(kid)
        return key

    async def _refresh(self, *, force: bool = False) -> None:
        async with self._lock:
            now = time.monotonic()
            if not force and self._keys is not None and now < self._expires_at:
                return
            if (
                force
                and self._last_forced_refresh is not None
                and now - self._last_forced_refresh
                < self._min_forced_refresh_seconds
            ):
                return
            if force:
                self._last_forced_refresh = now
            self._keys = await self._fetch()
            self._expires_at = time.monotonic() + self._cache_seconds

    async def _fetch(self) -> dict[str, Any]:
        try:
            if self._client is not None:
                response = await self._client.get(self._url)
            else:
                async with httpx.AsyncClient(
                    timeout=JWKS_TIMEOUT_SECONDS
                ) as client:
                    response = await client.get(self._url)
        except httpx.HTTPError as exc:
            raise JwksUnavailableError("signing keys unavailable") from exc

        if response.status_code != 200:
            raise JwksUnavailableError("signing keys unavailable")
        try:
            document = response.json()
        except ValueError as exc:
            raise JwksUnavailableError("signing keys unavailable") from exc

        raw_keys = document.get("keys") if isinstance(document, dict) else None
        if not isinstance(raw_keys, list) or not raw_keys:
            raise JwksUnavailableError("signing keys unavailable")

        keys: dict[str, Any] = {}
        for raw in raw_keys:
            if not isinstance(raw, dict):
                continue
            kid = raw.get("kid")
            if not isinstance(kid, str) or not kid:
                continue
            if raw.get("kty") != "EC" or raw.get("crv") != "P-256":
                continue
            try:
                keys[kid] = jwt.PyJWK(raw, algorithm="ES256").key
            except (jwt.PyJWTError, ValueError, TypeError):
                continue
        if not keys:
            raise JwksUnavailableError("signing keys unavailable")
        return keys


class SupabaseTokenVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks: JwksProvider,
        leeway_seconds: int = CLOCK_LEEWAY_SECONDS,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._jwks = jwks
        self._leeway = leeway_seconds

    async def verify(self, token: str) -> VerifiedToken:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenVerificationError("invalid bearer token") from exc
        if header.get("alg") not in ALLOWED_ALGORITHMS:
            raise TokenVerificationError("invalid bearer token")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise TokenVerificationError("invalid bearer token")

        key = await self._jwks.get_key(kid)
        if key is None:
            raise TokenVerificationError("invalid bearer token")

        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=list(ALLOWED_ALGORITHMS),
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": list(REQUIRED_CLAIMS)},
            )
        except jwt.PyJWTError as exc:
            raise TokenVerificationError("invalid bearer token") from exc

        return self._validated(claims)

    def _validated(self, claims: Mapping[str, Any]) -> VerifiedToken:
        if claims.get("is_anonymous") is True:
            raise TokenVerificationError("invalid bearer token")

        subject = _uuid_claim(claims, "sub")
        session_id = _uuid_claim(claims, "session_id")
        aal = claims.get("aal")
        if aal not in {"aal1", "aal2"}:
            raise TokenVerificationError("invalid bearer token")

        email = claims.get("email")
        if not isinstance(email, str):
            raise TokenVerificationError("invalid bearer token")
        email = email.strip().lower()
        if not email or "@" not in email or any(char.isspace() for char in email):
            raise TokenVerificationError("invalid bearer token")

        issued_at = _timestamp_claim(claims, "iat")
        expires_at = _timestamp_claim(claims, "exp")
        return VerifiedToken(
            sub=subject,
            email=email,
            aal=aal,
            session_id=session_id,
            issued_at=issued_at,
            expires_at=expires_at,
            claims=claims,
        )


def _uuid_claim(claims: Mapping[str, Any], name: str) -> uuid.UUID:
    value = claims.get(name)
    if not isinstance(value, str):
        raise TokenVerificationError("invalid bearer token")
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise TokenVerificationError("invalid bearer token") from exc


def _timestamp_claim(claims: Mapping[str, Any], name: str) -> datetime:
    value = claims.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TokenVerificationError("invalid bearer token")
    try:
        return datetime.fromtimestamp(value, UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise TokenVerificationError("invalid bearer token") from exc
