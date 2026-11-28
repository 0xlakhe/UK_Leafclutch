from __future__ import annotations

import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.errors import error_body
from app.db.types import uuid7

logger = logging.getLogger(__name__)

NO_STORE_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/admin/",
    "/api/v1/public/enquiries",
    "/api/v1/preview/",
)


async def request_context_middleware(request: Request, call_next):
    request_id = str(uuid7())
    request.state.request_id = request_id

    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - last-resort envelope, no details leak
        logger.error(
            "unhandled request error request_id=%s type=%s",
            request_id,
            type(exc).__name__,
        )
        response = JSONResponse(
            status_code=500,
            content=error_body(
                "internal_error", "Something went wrong.", request_id
            ),
        )

    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith(NO_STORE_PREFIXES):
        response.headers["Cache-Control"] = "no-store"
    return response
