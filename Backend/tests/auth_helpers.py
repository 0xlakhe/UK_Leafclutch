"""Helpers that mint local ES256 tokens; tests never call a Supabase project."""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.ids import uuid7

KID = "test-signing-key"


def _b64url_uint(value: int) -> str:
    # PyJWT's ES256 key parser requires fixed-width 32-byte P-256 coordinates.
    raw = value.to_bytes(32, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate_keypair(kid: str = KID):
    private_key = ec.generate_private_key(ec.SECP256R1())
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": _b64url_uint(numbers.x),
        "y": _b64url_uint(numbers.y),
        "kid": kid,
        "alg": "ES256",
        "use": "sig",
    }
    return private_key, jwk


def public_key(jwk: dict[str, Any]):
    return jwt.PyJWK(jwk, algorithm="ES256").key


def jwks_document(*jwks: dict[str, Any]) -> dict[str, Any]:
    return {"keys": list(jwks)}


def mint_token(
    private_key,
    *,
    sub: uuid.UUID,
    email: str | None = None,
    aal: str = "aal2",
    session_id: uuid.UUID | None = None,
    issuer: str | None = None,
    audience: str | None = None,
    expires_in: int = 3600,
    issued_at: datetime | None = None,
    kid: str = KID,
    headers: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    now = issued_at or datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": str(sub),
        "email": email or f"{sub.hex}@example.test",
        "role": "authenticated",
        "aal": aal,
        "session_id": str(session_id or uuid.uuid4()),
        "is_anonymous": False,
        "iss": issuer or os.environ["SUPABASE_JWT_ISSUER"],
        "aud": audience or os.environ["SUPABASE_JWT_AUDIENCE"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    if extra:
        claims.update(extra)
    return jwt.encode(
        claims,
        private_key,
        algorithm="ES256",
        headers={"kid": kid, **(headers or {})},
    )


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


async def create_profile(
    connection: AsyncConnection,
    *,
    role: str = "Admin",
    email: str | None = None,
    name: str = "Test user",
    disabled: bool = False,
    last_seen_at: datetime | None = None,
    mfa_enrolled_at: datetime | None = None,
    last_sign_in_at: datetime | None = None,
    user_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Insert the auth stub row and matching public.users profile."""
    user_id = user_id or uuid7()
    email = email or f"{user_id.hex}@example.test"
    await connection.execute(
        text("INSERT INTO auth.users (id, email) VALUES (:id, :email)"),
        {"id": user_id, "email": email},
    )
    await connection.execute(
        text(
            "INSERT INTO users "
            "(id, name, email, role, disabled_at, last_seen_at, mfa_enrolled_at, "
            "last_sign_in_at) VALUES (:id, :name, :email, :role, :disabled, "
            ":last_seen, :mfa, :last_sign_in)"
        ),
        {
            "id": user_id,
            "name": name,
            "email": email,
            "role": role,
            "disabled": datetime.now(UTC) if disabled else None,
            "last_seen": last_seen_at,
            "mfa": mfa_enrolled_at,
            "last_sign_in": last_sign_in_at,
        },
    )
    return user_id


async def create_invite(
    connection: AsyncConnection,
    *,
    email: str = "invitee@example.test",
    name: str = "Invited Name",
    role: str = "Editor",
    expires_at: datetime | None = None,
    created_at: datetime | None = None,
    accepted_at: datetime | None = None,
    revoked_at: datetime | None = None,
    invited_by_user_id: uuid.UUID | None = None,
    token: str | None = None,
) -> tuple[uuid.UUID, str]:
    """Insert an app-managed invite and return (id, raw token)."""
    invite_id = uuid7()
    token = token or secrets.token_urlsafe(32)
    created_at = created_at or datetime.now(UTC)
    expires_at = expires_at or created_at + timedelta(days=7)
    await connection.execute(
        text(
            "INSERT INTO invites "
            "(id, name, email, role, token_hash, invited_by_user_id, created_at, "
            "expires_at, accepted_at, revoked_at) "
            "VALUES (:id, :name, :email, :role, :hash, :invited_by, :created_at, "
            ":expires_at, :accepted_at, :revoked_at)"
        ),
        {
            "id": invite_id,
            "name": name,
            "email": email,
            "role": role,
            "hash": hashlib.sha256(token.encode()).hexdigest(),
            "invited_by": invited_by_user_id,
            "created_at": created_at,
            "expires_at": expires_at,
            "accepted_at": accepted_at,
            "revoked_at": revoked_at,
        },
    )
    return invite_id, token


class FakeSupabaseAdmin:
    """Injectable Admin API stand-in; records calls and never touches the network."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.deleted: list[uuid.UUID] = []
        self.created_user_id: uuid.UUID | None = None
        self.error: Exception | None = None
        self.error_on_delete: Exception | None = None
        self.on_create: Callable[[str, uuid.UUID], Awaitable[None]] | None = None
        self.banned: list[uuid.UUID] = []
        self.unbanned: list[uuid.UUID] = []
        self.error_on_ban: Exception | None = None
        self.error_on_unban: Exception | None = None
        self.recovery_emails: list[str] = []
        self.recovery_redirects: list[str] = []
        self.recovery_link: str | None = None
        self.error_on_recovery: Exception | None = None
        self.factors: dict[uuid.UUID, list[uuid.UUID]] = {}
        self.factor_lookups: list[uuid.UUID] = []
        self.deleted_factors: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.error_on_factors: Exception | None = None

    async def create_user(self, email: str, password: str) -> uuid.UUID:
        self.calls.append({"email": email, "password": password})
        if self.error is not None:
            raise self.error
        self.created_user_id = self.created_user_id or uuid7()
        if self.on_create is not None:
            await self.on_create(email, self.created_user_id)
        return self.created_user_id

    async def delete_user(self, user_id: uuid.UUID) -> None:
        self.deleted.append(user_id)
        if self.error_on_delete is not None:
            raise self.error_on_delete

    async def ban_user(self, user_id: uuid.UUID) -> None:
        if self.error_on_ban is not None:
            raise self.error_on_ban
        self.banned.append(user_id)

    async def unban_user(self, user_id: uuid.UUID) -> None:
        if self.error_on_unban is not None:
            raise self.error_on_unban
        self.unbanned.append(user_id)

    async def generate_recovery_link(self, email: str, redirect_to: str) -> str:
        if self.error_on_recovery is not None:
            raise self.error_on_recovery
        self.recovery_emails.append(email)
        self.recovery_redirects.append(redirect_to)
        return self.recovery_link or (
            "https://test-project.supabase.co/auth/v1/verify?"
            f"token=recovery-{uuid.uuid4().hex}&type=recovery"
        )

    async def list_totp_factors(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        if self.error_on_factors is not None:
            raise self.error_on_factors
        self.factor_lookups.append(user_id)
        return list(self.factors.get(user_id, []))

    async def delete_factor(
        self, user_id: uuid.UUID, factor_id: uuid.UUID
    ) -> None:
        if self.error_on_factors is not None:
            raise self.error_on_factors
        self.deleted_factors.append((user_id, factor_id))
