from __future__ import annotations

import logging
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.errors import error_body
from app.core.observability import capture_exception
from app.db.ids import uuid7

logger = logging.getLogger(__name__)

NO_STORE_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/admin/",
    "/api/v1/public/enquiries",
    "/api/v1/preview/",
)

# The raw invite token is a credential in the URL path. Log the route shape,
# never the value, so access logs and error reports cannot replay an invite.
# Only the exact acceptance route is safe; trailing slashes, extra segments and
# malformed scanner paths after the prefix are all redacted.
_INVITE_PREFIX = "/api/v1/auth/invites/"
_INVITE_ACCEPT_PATH = "/api/v1/auth/invites/accept"
_INVITE_TOKEN_PATH = "/api/v1/auth/invites/{token}"


def _safe_path(path: str) -> str:
    if path == _INVITE_ACCEPT_PATH:
        return path
    if path.startswith(_INVITE_PREFIX):
        return _INVITE_TOKEN_PATH
    return path


async def request_context_middleware(request: Request, call_next):
    request_id = str(uuid7())
    request.state.request_id = request_id
    started = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - last-resort envelope, no details leak
        capture_exception(exc, request_id=request_id)
        logger.error(
            "unhandled request error request_id=%s exception_type=%s",
            request_id,
            type(exc).__name__,
            extra={
                "event": "unhandled_request_error",
                "request_id": request_id,
                "exception_type": type(exc).__name__,
            },
        )
        response = JSONResponse(
            status_code=500,
            content=error_body(
                "internal_error", "Something went wrong.", request_id
            ),
            headers={"Cache-Control": "no-store"},
        )

    duration_ms = round((time.perf_counter() - started) * 1000, 3)
    safe_path = _safe_path(request.url.path)
    logger.info(
        "request completed request_id=%s method=%s path=%s status=%d duration_ms=%.3f",
        request_id,
        request.method,
        safe_path,
        response.status_code,
        duration_ms,
        extra={
            "event": "request_completed",
            "request_id": request_id,
            "method": request.method,
            "path": safe_path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )

    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith(NO_STORE_PREFIXES):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith("/api/v1/admin/"):
        response.headers["X-Robots-Tag"] = "noindex"
    return response
