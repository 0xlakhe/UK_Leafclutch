"""Auth and BFF dependencies."""

from __future__ import annotations

import ipaddress
import secrets

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.supabase_admin import HttpSupabaseAdminClient
from app.core.config import Settings, get_settings
from app.core.errors import APIError
from app.core.security import (
    JwksUnavailableError,
    RemoteJwksProvider,
    SupabaseTokenVerifier,
    TokenVerificationError,
    VerifiedToken,
)
from app.db.models import User
from app.db.session import get_session
from app.features.auth.service import load_profile, touch_session

bearer_scheme = HTTPBearer(auto_error=False)

def _remote_jwks(url: str) -> RemoteJwksProvider:
    return RemoteJwksProvider(url)


def get_token_verifier(
    settings: Settings = Depends(get_settings),
) -> SupabaseTokenVerifier:
    issuer = settings.supabase_jwt_issuer
    jwks_url = settings.supabase_jwks_url
    if not issuer or not jwks_url:
        raise APIError(503, "dependency_unavailable")
    return SupabaseTokenVerifier(
        issuer=issuer,
        audience=settings.supabase_jwt_audience,
        jwks=_remote_jwks(jwks_url),
    )


def get_supabase_admin_client(
    settings: Settings = Depends(get_settings),
) -> HttpSupabaseAdminClient:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise APIError(503, "dependency_unavailable")
    return HttpSupabaseAdminClient(
        base_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key,
    )


async def get_verified_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    verifier: SupabaseTokenVerifier = Depends(get_token_verifier),
) -> VerifiedToken:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise APIError(401, "invalid_token")
    try:
        return await verifier.verify(credentials.credentials)
    except TokenVerificationError as exc:
        raise APIError(401, "invalid_token") from exc
    except JwksUnavailableError as exc:
        raise APIError(503, "dependency_unavailable") from exc


async def require_bff_secret(
    x_bff_secret: str | None = Header(default=None, alias="X-BFF-Secret"),
    settings: Settings = Depends(get_settings),
) -> None:
    expected = settings.bff_shared_secret
    if not expected:
        raise APIError(503, "dependency_unavailable")
    if not x_bff_secret or not secrets.compare_digest(x_bff_secret, expected):
        raise APIError(401, "unauthorized")


async def require_client_ip(
    x_client_ip: str | None = Header(default=None, alias="X-Client-IP"),
    _: None = Depends(require_bff_secret),
) -> str:
    """The visitor IP forwarded by the BFF, validated and canonicalised.

    Only the BFF may call the enquiry route, and it sets ``X-Client-IP`` from
    Cloudflare's ``CF-Connecting-IP`` read at its own edge. FastAPI never reads
    ``CF-Connecting-IP`` from the browser-facing request and never trusts the
    socket peer behind the BFF. The value is used for the limiter only; it is
    never stored, logged, audited or put in an email.
    """
    if not x_client_ip:
        raise APIError(400, "invalid_client_ip")
    value = x_client_ip.strip()
    if not value or len(value) > 64:
        raise APIError(400, "invalid_client_ip")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError as exc:
        raise APIError(400, "invalid_client_ip") from exc


async def _require_staff_profile(
    token: VerifiedToken, session: AsyncSession
) -> User:
    profile = await load_profile(session, token, enforce_idle=True, lock=True)
    if token.aal != "aal2":
        raise APIError(403, "mfa_required")
    if profile.role not in {"Admin", "Editor"}:
        raise APIError(403, "forbidden")
    await touch_session(session, profile, token)
    return profile


async def require_staff(
    token: VerifiedToken = Depends(get_verified_token),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Authenticate an Admin or Editor with a verified second factor.

    The role comes only from ``public.users``; it is never read from a JWT
    claim or ``user_metadata``. The idle boundary and disabled-profile check
    are the same ones ``GET /auth/me`` uses. Authenticated admin requests
    refresh ``last_seen_at`` and record the first ``aal2`` enrolment.
    """
    return await _require_staff_profile(token, session)


async def require_admin(
    token: VerifiedToken = Depends(get_verified_token),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Authenticate an Admin with a verified second factor.

    Editors pass the staff gate and are then rejected for Admin-only actions.
    """
    profile = await _require_staff_profile(token, session)
    if profile.role != "Admin":
        raise APIError(403, "forbidden")
    return profile
