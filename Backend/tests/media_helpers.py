"""Fake Supabase Storage adapter used by the media tests.

The suite never calls Supabase Storage. The fake keeps a small in-memory object
store so HEAD, copy and delete behave like the real API, and it records the
operations the service asks for (bucket, key, MIME type, byte size and
signed-URL expiry). A test can fail a specific operation once to exercise the
service's compensation and retry paths.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.features.media.storage import (
    ObjectInfo,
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
class CopyCall:
    source_bucket: str
    source_key: str
    destination_bucket: str
    destination_key: str


@dataclass(frozen=True)
class DeleteCall:
    bucket: str
    object_key: str


@dataclass(frozen=True)
class HeadCall:
    bucket: str
    object_key: str


class FakeStorage:
    """Injectable stand-in for the Storage adapter."""

    def __init__(self) -> None:
        self.upload_calls: list[UploadCall] = []
        self.download_calls: list[DownloadCall] = []
        self.copy_calls: list[CopyCall] = []
        self.delete_calls: list[DeleteCall] = []
        self.head_calls: list[HeadCall] = []
        self.public_calls: list[tuple[str, str]] = []
        self.objects: dict[tuple[str, str], ObjectInfo] = {}
        self.error: Exception | None = None
        self.failures: dict[str, list[Exception]] = {}
        self.upload_expires_in = 7200

    def fail_next(self, method: str, error: Exception | None = None) -> None:
        """Fail the next call of one adapter method, then behave normally."""
        self.failures.setdefault(method, []).append(
            error or StorageUnavailableError("storage unavailable")
        )

    def _maybe_fail(self, method: str) -> None:
        if self.error is not None:
            raise self.error
        queued = self.failures.get(method)
        if queued:
            raise queued.pop(0)

    def put_object(
        self,
        bucket: str,
        object_key: str,
        *,
        mime_type: str = "image/jpeg",
        byte_size: int = 1024,
    ) -> None:
        self.objects[(bucket, object_key)] = ObjectInfo(
            byte_size=byte_size,
            mime_type=mime_type,
            etag=f"etag-{object_key}",
        )

    def has_object(self, bucket: str, object_key: str) -> bool:
        return (bucket, object_key) in self.objects

    async def create_signed_upload(
        self,
        *,
        bucket: str,
        object_key: str,
        mime_type: str,
        byte_size: int,
    ) -> SignedUpload:
        self._maybe_fail("create_signed_upload")
        self.upload_calls.append(
            UploadCall(
                bucket=bucket,
                object_key=object_key,
                mime_type=mime_type,
                byte_size=byte_size,
            )
        )
        # The signed PUT succeeds in these tests, so the object exists before
        # completion. A test can remove it with ``objects.pop`` to model a
        # missing or unfinished upload.
        self.put_object(bucket, object_key, mime_type=mime_type, byte_size=byte_size)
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
        self._maybe_fail("signed_download_url")
        self.download_calls.append(
            DownloadCall(bucket=bucket, object_key=object_key, expires_in=expires_in)
        )
        return (
            f"{FAKE_BASE_URL}/storage/v1/object/sign/{bucket}/{object_key}"
            f"?token=fake-{expires_in}"
        )

    async def head_object(
        self, *, bucket: str, object_key: str
    ) -> ObjectInfo | None:
        self._maybe_fail("head_object")
        self.head_calls.append(HeadCall(bucket=bucket, object_key=object_key))
        return self.objects.get((bucket, object_key))

    async def copy_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None:
        self._maybe_fail("copy_object")
        self.copy_calls.append(
            CopyCall(
                source_bucket=source_bucket,
                source_key=source_key,
                destination_bucket=destination_bucket,
                destination_key=destination_key,
            )
        )
        source = self.objects.get((source_bucket, source_key))
        if source is None:
            raise StorageUnavailableError("source object is missing")
        # A destination that already exists is a successful idempotent retry.
        self.objects.setdefault(
            (destination_bucket, destination_key), source
        )

    async def delete_object(self, *, bucket: str, object_key: str) -> None:
        self._maybe_fail("delete_object")
        self.delete_calls.append(DeleteCall(bucket=bucket, object_key=object_key))
        self.objects.pop((bucket, object_key), None)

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
