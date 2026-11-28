"""Sentry wiring and the redaction boundary for error events.

``SENTRY_DSN`` is optional. Without it every helper is a no-op, so local tests
and a development machine never contact Sentry. With it, the API and the
workers send one error per unhandled failure and one message per permanently
failed outbox row; default PII is disabled and the event is scrubbed before it
leaves the process.

The scrubber removes request bodies, headers, cookies and query strings, keeps
only the user id, strips sensitive keys from extras and contexts, redacts the
raw invite-token path, and masks email addresses, bearer tokens and
``key=value`` secrets in every remaining string.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_REDACTED = "[Filtered]"

_INVITE_TOKEN_PATH = re.compile(
    r"/api/v1/auth/invites/(?!accept(?:/|$|\?))[^/\s?#\"']+"
)
_URL_WITH_QUERY = re.compile(r"(?P<url>https?://[^\s?#\"']+)\?[^\s\"']*")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_HASH = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_KEY_VALUE_SECRET = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|"
    r"email|recipient)\s*=\s*[^&\s,;]+"
)

_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "email",
    "recipient",
    "message",
    "note",
    "body",
    "recovery",
    "totp",
    "credential",
    "session",
    "user_agent",
    "hash",
    "content",
    "text",
    "dsn",
)
_SENSITIVE_EXACT_KEYS = {
    "data",
    "headers",
    "cookies",
    "query_string",
    "env",
    "vars",
    "ip",
    "text",
}


def init_sentry(settings: Settings | None = None) -> bool:
    """Initialise Sentry when a DSN is configured; otherwise do nothing."""
    settings = settings or get_settings()
    dsn = (settings.sentry_dsn or "").strip()
    if not dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=settings.sentry_environment,
            send_default_pii=False,
            max_request_body_size="never",
            include_local_variables=False,
            attach_stacktrace=False,
            default_integrations=False,
            integrations=[FastApiIntegration(transaction_style="endpoint")],
            traces_sample_rate=0.0,
            before_send=scrub_event,
            before_send_transaction=scrub_event,
            before_breadcrumb=scrub_breadcrumb,
        )
    except Exception:  # pragma: no cover - a bad DSN must not stop the API
        logger.error(
            "sentry init failed",
            extra={"event": "sentry_init_failed"},
        )
        return False
    return True


def sentry_is_enabled() -> bool:
    try:
        return bool(sentry_sdk.get_client().is_active())
    except Exception:  # pragma: no cover - defensive around an optional client
        return False


def capture_exception(exc: BaseException, *, request_id: str | None = None) -> None:
    """Send one scrubbed exception; a no-op without a DSN."""
    if not sentry_is_enabled():
        return
    try:
        if request_id:
            sentry_sdk.capture_exception(exc, tags={"request_id": request_id})
        else:
            sentry_sdk.capture_exception(exc)
    except Exception:  # pragma: no cover - observability never breaks a request
        logger.warning("sentry capture failed exception_type=%s", type(exc).__name__)


def capture_permanent_outbox_failure(
    *, outbox_id: str, kind: str, error_type: str
) -> None:
    """Report a permanent send failure with identifiers only, never content."""
    if not sentry_is_enabled():
        return
    try:
        sentry_sdk.capture_message(
            "Email delivery permanently failed",
            level="error",
            tags={
                "event": "email_delivery_failed",
                "outbox_id": outbox_id,
                "kind": kind,
                "error_type": error_type,
            },
        )
    except Exception:  # pragma: no cover - observability never breaks delivery
        logger.warning("sentry capture failed for outbox_id=%s", outbox_id)


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    if lowered in _SENSITIVE_EXACT_KEYS:
        return True
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def _scrub_string(value: str) -> str:
    value = _INVITE_TOKEN_PATH.sub("/api/v1/auth/invites/{token}", value)
    value = _URL_WITH_QUERY.sub(r"\g<url>?[Filtered]", value)
    value = _BEARER.sub("Bearer [Filtered]", value)
    value = _KEY_VALUE_SECRET.sub(lambda match: f"{match.group(1)}={_REDACTED}", value)
    value = _EMAIL.sub(_REDACTED, value)
    return _HASH.sub(_REDACTED, value)


def _redact_url(value: str) -> str:
    try:
        parts = urlsplit(value)
    except ValueError:
        return _scrub_string(value)
    path = _INVITE_TOKEN_PATH.sub("/api/v1/auth/invites/{token}", parts.path)
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _scrub_value(
    value: Any, *, key: str | None = None, filter_keys: bool = True
) -> Any:
    if key is not None and filter_keys and _is_sensitive_key(key):
        return _REDACTED
    if isinstance(value, dict):
        return {
            item_key: _scrub_value(
                item_value, key=str(item_key), filter_keys=filter_keys
            )
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _scrub_value(item, key=key, filter_keys=filter_keys) for item in value
        ]
    if isinstance(value, str):
        return _scrub_string(value)
    return value


def _scrub_exception(exception: Any) -> Any:
    cleaned = _scrub_value(exception, filter_keys=True)
    if not isinstance(cleaned, dict):
        return cleaned
    for value in cleaned.get("values", []):
        if not isinstance(value, dict):
            continue
        stacktrace = value.get("stacktrace")
        if not isinstance(stacktrace, dict):
            continue
        for frame in stacktrace.get("frames", []):
            if isinstance(frame, dict):
                frame.pop("vars", None)
    return cleaned


def scrub_event(event: Any, hint: Any) -> Any:
    """Remove request PII and secrets from an error or transaction event."""
    if not isinstance(event, dict):
        return event

    request = event.get("request")
    if isinstance(request, dict):
        clean_request: dict[str, Any] = {}
        if isinstance(request.get("method"), str):
            clean_request["method"] = request["method"]
        if isinstance(request.get("url"), str):
            clean_request["url"] = _redact_url(request["url"])
        event["request"] = clean_request

    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = (
            {"id": user["id"]} if isinstance(user.get("id"), str) else {}
        )

    for section in ("extra", "contexts", "tags", "breadcrumbs", "spans"):
        if section in event:
            event[section] = _scrub_value(event[section], filter_keys=True)

    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        event["logentry"] = _scrub_value(logentry, filter_keys=False)

    for key in ("message", "culprit"):
        if isinstance(event.get(key), str):
            event[key] = _scrub_string(event[key])

    if "exception" in event:
        event["exception"] = _scrub_exception(event["exception"])
    if isinstance(event.get("transaction"), str):
        event["transaction"] = _scrub_string(event["transaction"])
    return event


def scrub_breadcrumb(breadcrumb: Any, hint: Any) -> Any:
    if not isinstance(breadcrumb, dict):
        return breadcrumb
    return _scrub_value(breadcrumb, filter_keys=True)
