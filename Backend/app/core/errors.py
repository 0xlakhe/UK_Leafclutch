"""One error envelope for every API failure, as defined by docs/api.md."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

MESSAGES = {
    "malformed_request": "The request body could not be read.",
    "unauthorized": "Request not authorised.",
    "invalid_token": "Sign in again.",
    "session_idle": "Your session expired from inactivity. Sign in again.",
    "forbidden": "You do not have access to this resource.",
    "mfa_required": "Verify your second factor before continuing.",
    "not_found": "Resource not found.",
    "version_conflict": "This item changed. Reload and try again.",
    "invalid_state": "This action is not allowed in the current state.",
    "approval_required": "Approval is required before this can be published.",
    "approval_expired": "The approval has expired.",
    "privacy_unavailable": "The privacy notice is not available yet.",
    "privacy_notice_changed": "The privacy notice changed. Reload the form.",
    "category_in_use": "This category is still in use.",
    "last_admin": "The last active Admin cannot be disabled or demoted.",
    "media_in_use": "This media is still in use.",
    "email_conflict": "This email address already belongs to another staff profile.",
    "validation_error": "Check the highlighted fields.",
    "rate_limited": "Too many requests. Try again shortly.",
    "dependency_unavailable": "A dependency is unavailable. Try again shortly.",
    "turnstile_failed": "The anti-spam check failed. Try again.",
    "invalid_client_ip": "The visitor address could not be read.",
    "internal_error": "Something went wrong.",
}

STATUS_CODES = {
    400: "malformed_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "invalid_state",
    429: "rate_limited",
    503: "dependency_unavailable",
}


class APIError(Exception):
    """A contract error with a stable code and a safe message."""

    def __init__(
        self,
        status_code: int,
        code: str,
        *,
        message: str | None = None,
        fields: Mapping[str, str] | None = None,
        details: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message or MESSAGES.get(code, MESSAGES["internal_error"])
        self.fields = dict(fields) if fields else None
        self.details = dict(details) if details else None
        self.headers = dict(headers) if headers else None


def error_body(
    code: str,
    message: str,
    request_id: str,
    *,
    fields: Mapping[str, str] | None = None,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if fields:
        error["fields"] = dict(fields)
    if details:
        error["details"] = dict(details)
    return {"error": error}


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def _headers(exc: APIError) -> dict[str, str]:
    headers = {"Cache-Control": "no-store"}
    headers.update(exc.headers or {})
    if exc.status_code == 401:
        headers.setdefault("WWW-Authenticate", "Bearer")
    return headers


async def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, APIError)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(
            exc.code,
            exc.message,
            request_id(request),
            fields=exc.fields,
            details=exc.details,
        ),
        headers=_headers(exc),
    )


async def validation_error_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields: dict[str, str] = {}
    for error in exc.errors():
        location = [
            str(part)
            for part in error.get("loc", ())
            if part not in {"body", "query", "path", "header"}
        ]
        field = ".".join(location) or "request"
        fields.setdefault(field, str(error.get("msg") or "Invalid value."))
    return JSONResponse(
        status_code=422,
        content=error_body(
            "validation_error", MESSAGES["validation_error"], request_id(request), fields=fields
        ),
        headers={"Cache-Control": "no-store"},
    )


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = STATUS_CODES.get(exc.status_code, "internal_error")
    message = MESSAGES[code]
    headers = {"Cache-Control": "no-store"}
    headers.update(exc.headers or {})
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, message, request_id(request)),
        headers=headers,
    )
