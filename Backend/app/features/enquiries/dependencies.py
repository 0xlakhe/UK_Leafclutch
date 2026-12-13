"""Public enquiry dependencies."""

from __future__ import annotations

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.rate_limit import FixedWindowRateLimiter, RateLimiter
from app.features.enquiries.turnstile import (
    CloudflareTurnstileVerifier,
    TurnstileVerifier,
    UnavailableTurnstileVerifier,
)


def _default_rate_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter()


def get_rate_limiter() -> RateLimiter:
    """Process-local Phase 1 limiter; override this dependency in tests."""
    return _default_rate_limiter()


def get_turnstile_verifier(
    settings: Settings = Depends(get_settings),
) -> TurnstileVerifier:
    if not settings.turnstile_secret_key:
        return UnavailableTurnstileVerifier()
    return CloudflareTurnstileVerifier(secret_key=settings.turnstile_secret_key)
