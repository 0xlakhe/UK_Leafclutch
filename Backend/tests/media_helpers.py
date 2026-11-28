"""Fake Supabase Storage adapter used by the media tests.

The suite never calls Supabase Storage. The fake records the scope the service
asks for (bucket, key, MIME type, byte size and signed-URL expiry) so tests can
assert the rules without network access.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.storage import (
    SignedUpload,
    StorageUnavailableError,
)

FAKE_BASE_URL = "https://storage.test"


@dataclass(frozen=True)
class UploadCall:
    bucket: str
    object_key: str
    mime_type: str
    byte_size: int


@dataclass(frozen=True)
class DownloadCall:
    bucket: str
    object_key: str
    expires_in: int


@dataclass(frozen=True)
class MoveCall:
    source_bucket: str
    source_key: str
    destination_bucket: str
    destination_key: str


class FakeStorage:
    """Injectable stand-in for the Storage adapter."""

    def __init__(self) -> None:
        self.upload_calls: list[UploadCall] = []
        self.download_calls: list[DownloadCall] = []
        self.move_calls: list[MoveCall] = []
        self.public_calls: list[tuple[str, str]] = []
        self.error: Exception | None = None
        self.upload_expires_in = 7200

    def _maybe_fail(self) -> None:
        if self.error is not None:
            raise self.error

    async def create_signed_upload(
        self,
        *,
        bucket: str,
        object_key: str,
        mime_type: str,
        byte_size: int,
    ) -> SignedUpload:
        self._maybe_fail()
        self.upload_calls.append(
            UploadCall(
                bucket=bucket,
                object_key=object_key,
                mime_type=mime_type,
                byte_size=byte_size,
            )
        )
        token = hashlib.sha256(f"{bucket}/{object_key}".encode()).hexdigest()
        return SignedUpload(
            bucket=bucket,
            object_key=object_key,
            upload_url=(
                f"{FAKE_BASE_URL}/storage/v1/object/upload/sign/"
                f"{bucket}/{object_key}?token=fake-{token}"
            ),
            method="PUT",
            headers={"content-type": mime_type, "x-upsert": "false"},
            expires_at=datetime.now(UTC) + timedelta(seconds=self.upload_expires_in),
        )

    async def signed_download_url(
        self, *, bucket: str, object_key: str, expires_in: int
    ) -> str:
        self._maybe_fail()
        self.download_calls.append(
            DownloadCall(bucket=bucket, object_key=object_key, expires_in=expires_in)
        )
        return (
            f"{FAKE_BASE_URL}/storage/v1/object/sign/{bucket}/{object_key}"
            f"?token=fake-{expires_in}"
        )

    async def move_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None:
        self._maybe_fail()
        self.move_calls.append(
            MoveCall(
                source_bucket=source_bucket,
                source_key=source_key,
                destination_bucket=destination_bucket,
                destination_key=destination_key,
            )
        )

    def public_url(self, *, bucket: str, object_key: str) -> str:
        self.public_calls.append((bucket, object_key))
        return (
            f"{FAKE_BASE_URL}/storage/v1/object/public/{bucket}/{object_key}"
        )


def storage_error() -> StorageUnavailableError:
    return StorageUnavailableError("storage unavailable")


def fake_media_row(
    *,
    bucket: str,
    object_key: str,
    mime_type: str = "image/jpeg",
    byte_size: int = 1024,
    visibility: str = "public",
    alt_text: str | None = "A description",
    uploader_id: Any | None = None,
) -> dict[str, Any]:
    """Values for a direct media insert when a test needs an existing row."""
    return {
        "bucket": bucket,
        "object_key": object_key,
        "original_filename": object_key,
        "mime_type": mime_type,
        "byte_size": byte_size,
        "checksum": "checksum",
        "alt_text": alt_text,
        "visibility": visibility,
        "uploader_user_id": uploader_id,
    }
