"""Opaque keyset cursors for admin lists.

The timestamp cursor carries the last row's ``created_at`` and ``id`` for the
newest-first ``(created_at DESC, id DESC)`` lists and versions. The declared
order cursor carries an order name, the non-id key values and the last row's
``id``; the collection adapter supplies the expected key types. Both are
base64url so clients treat them as opaque and cannot depend on the encoding.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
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


def _serialise_key_value(value: Any) -> Any:
    if isinstance(value, bool):
        raise TypeError("boolean cursor keys are not supported")
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"unsupported cursor key type: {type(value).__name__}")


def encode_keyset_cursor(
    order_name: str,
    values: Sequence[Any],
    item_id: UUID,
) -> str:
    payload = {
        "order": order_name,
        "values": [_serialise_key_value(value) for value in values],
        "id": str(item_id),
    }
    encoded = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


def _decode_key_value(value: Any, expected_type: type[Any]) -> Any:
    if expected_type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("cursor key is not an integer")
        return value
    if expected_type is str:
        if not isinstance(value, str):
            raise ValueError("cursor key is not a string")
        return value
    if expected_type is UUID:
        if not isinstance(value, str):
            raise ValueError("cursor key is not a UUID")
        return UUID(value)
    raise ValueError("unsupported cursor key type")


def decode_keyset_cursor(
    cursor: str,
    *,
    order_name: str,
    value_types: Sequence[type[Any]],
) -> tuple[tuple[Any, ...], UUID]:
    try:
        if not isinstance(cursor, str) or not cursor:
            raise ValueError("cursor must be a non-empty string")
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) != {
            "order",
            "values",
            "id",
        }:
            raise ValueError("cursor payload has the wrong shape")
        if payload["order"] != order_name:
            raise ValueError("cursor order does not match this list")
        raw_values = payload["values"]
        if not isinstance(raw_values, list) or len(raw_values) != len(value_types):
            raise ValueError("cursor key arity does not match this list")
        values = tuple(
            _decode_key_value(value, expected_type)
            for value, expected_type in zip(
                raw_values, value_types, strict=True
            )
        )
        raw_id = payload["id"]
        if not isinstance(raw_id, str):
            raise ValueError("cursor id is not a string")
        return values, UUID(raw_id)
    except (binascii.Error, TypeError, ValueError) as exc:
        raise APIError(
            422,
            "validation_error",
            fields={"cursor": "Enter a valid cursor."},
        ) from exc
