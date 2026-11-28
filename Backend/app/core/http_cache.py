"""Cache headers and ETags for the three public content reads.

The body is serialised once so the ETag always describes exactly the bytes sent.
A matching ``If-None-Match`` returns ``304`` with the same validators and no
body. Error responses are left alone: the contract makes only successful public
content cacheable.
"""

from __future__ import annotations

import hashlib

from fastapi import Request
from fastapi.responses import Response
from pydantic import BaseModel

PUBLIC_CACHE_CONTROL = "public, s-maxage=60, stale-while-revalidate=300"


def build_etag(body: bytes) -> str:
    """A strong, stable validator for one exact response body."""
    return f'"{hashlib.sha256(body).hexdigest()}"'


def etag_matches(if_none_match: str, etag: str) -> bool:
    """Weak comparison for GET, including ``*`` and comma-separated tags."""
    target = etag.removeprefix("W/")
    return any(
        candidate.strip() == "*"
        or candidate.strip().removeprefix("W/") == target
        for candidate in if_none_match.split(",")
    )


def public_json_response(request: Request, payload: BaseModel) -> Response:
    body = payload.model_dump_json().encode("utf-8")
    etag = build_etag(body)
    headers = {
        "ETag": etag,
        "Cache-Control": PUBLIC_CACHE_CONTROL,
    }
    if_none_match = request.headers.get("If-None-Match")
    if if_none_match is not None and etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)
    return Response(
        content=body,
        media_type="application/json",
        headers=headers,
    )
