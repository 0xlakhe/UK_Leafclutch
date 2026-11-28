"""Opaque keyset cursors for newest-first admin lists.

The cursor carries the last row's ``created_at`` and ``id``, which is enough
to resume the ``(created_at DESC, id DESC)`` ordering. It is base64url so
clients treat it as opaque and cannot depend on the encoding.
"""

from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime
from uuid import UUID

from app.core.errors import APIError


def encode_cursor(created_at: datetime, item_id: UUID) -> str:
    payload = json.dumps(
        {"created_at": created_at.isoformat(), "id": str(item_id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        created_at = datetime.fromisoformat(payload["created_at"])
        item_id = UUID(payload["id"])
        if created_at.tzinfo is None:
            raise ValueError("cursor timestamp is not timezone-aware")
        return created_at.astimezone(UTC), item_id
    except (binascii.Error, KeyError, TypeError, ValueError) as exc:
        raise APIError(
            422,
            "validation_error",
            fields={"cursor": "Enter a valid cursor."},
        ) from exc


def encode_offset_cursor(offset: int) -> str:
    """An opaque position for bounded, fixed-order collections."""
    payload = json.dumps({"offset": offset}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_offset_cursor(cursor: str) -> int:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        offset = int(payload["offset"])
        if offset < 0:
            raise ValueError("cursor offset is negative")
        return offset
    except (binascii.Error, KeyError, TypeError, ValueError) as exc:
        raise APIError(
            422,
            "validation_error",
            fields={"cursor": "Enter a valid cursor."},
        ) from exc
