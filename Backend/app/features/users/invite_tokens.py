"""Opaque staff invite token generation and hashing."""

from __future__ import annotations

import hashlib
import secrets

INVITE_TOKEN_BYTES = 32


def generate_invite_token() -> str:
    return secrets.token_urlsafe(INVITE_TOKEN_BYTES)


def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
