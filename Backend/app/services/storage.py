"""Supabase Storage adapter for the media slice.

The secret key stays server-side and is sent on the ``apikey`` header only:
``sb_secret_...`` keys are not JWTs and must not be echoed in an
``Authorization: Bearer`` header. Upload and download URLs handed to the
browser carry a storage-issued token, never the project secret.

The adapter is deliberately small and injectable. Tests replace it with a fake
so the suite never calls Supabase Storage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from urllib.parse import quote

import httpx

STORAGE_TIMEOUT_SECONDS = 30
UPLOAD_URL_TTL_SECONDS = 7200


class StorageUnavailableError(Exception):
    """Storage could not be reached or refused the request.

    The message is safe to classify but is never returned to a caller.
    """


@dataclass(frozen=True)
class SignedUpload:
    bucket: str
    object_key: str
    upload_url: str
    method: Literal["PUT"]
    headers: dict[str, str]
    expires_at: datetime


@dataclass(frozen=True)
class ObjectInfo:
    """The metadata Supabase Storage reports for a stored object."""

    byte_size: int
    mime_type: str | None
    etag: str | None = None


class StorageAdapter(Protocol):
    async def create_signed_upload(
        self,
        *,
        bucket: str,
        object_key: str,
        mime_type: str,
        byte_size: int,
    ) -> SignedUpload: ...

    async def signed_download_url(
        self, *, bucket: str, object_key: str, expires_in: int
    ) -> str: ...

    async def head_object(
        self, *, bucket: str, object_key: str
    ) -> ObjectInfo | None: ...

    async def copy_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None: ...

    async def delete_object(self, *, bucket: str, object_key: str) -> None: ...

    def public_url(self, *, bucket: str, object_key: str) -> str: ...


class SupabaseStorageAdapter:
    """Calls the Storage REST API with the server-side project secret."""

    def __init__(
        self,
        *,
        base_url: str,
        secret_key: str,
        timeout: float = STORAGE_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret_key = secret_key
        self._timeout = timeout
        self._client = client

    def headers(self, *, content_type: str | None = None) -> dict[str, str]:
        headers = {"apikey": self._secret_key}
        if content_type is not None:
            headers["content-type"] = content_type
        return headers

    def _absolute(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("/storage/v1/"):
            return f"{self._base_url}{path}"
        return f"{self._base_url}/storage/v1{path}"

    async def create_signed_upload(
        self,
        *,
        bucket: str,
        object_key: str,
        mime_type: str,
        byte_size: int,
    ) -> SignedUpload:
        path = (
            f"/storage/v1/object/upload/sign/{quote(bucket, safe='')}/"
            f"{quote(object_key, safe='/')}"
        )
        response = await self._request(
            "POST",
            path,
            headers=self.headers(content_type=mime_type),
        )
        payload = _safe_payload(response)
        url = payload.get("url")
        if response.is_error or not isinstance(url, str) or not url:
            raise StorageUnavailableError("signed upload creation failed")
        return SignedUpload(
            bucket=bucket,
            object_key=object_key,
            upload_url=self._absolute(url),
            method="PUT",
            headers={"content-type": mime_type, "x-upsert": "false"},
            expires_at=datetime.now(UTC)
            + timedelta(seconds=UPLOAD_URL_TTL_SECONDS),
        )

    async def signed_download_url(
        self, *, bucket: str, object_key: str, expires_in: int
    ) -> str:
        path = (
            f"/storage/v1/object/sign/{quote(bucket, safe='')}/"
            f"{quote(object_key, safe='/')}"
        )
        response = await self._request(
            "POST",
            path,
            headers=self.headers(),
            json={"expiresIn": expires_in},
        )
        payload = _safe_payload(response)
        signed_url = payload.get("signedURL") or payload.get("signedUrl")
        if response.is_error or not isinstance(signed_url, str) or not signed_url:
            raise StorageUnavailableError("signed download creation failed")
        return self._absolute(signed_url)

    async def head_object(
        self, *, bucket: str, object_key: str
    ) -> ObjectInfo | None:
        """Return stored object metadata, or ``None`` when it does not exist.

        A network or Storage error is not "missing": it raises so the caller
        fails closed instead of registering media whose object state is unknown.
        """
        path = (
            f"/storage/v1/object/{quote(bucket, safe='')}/"
            f"{quote(object_key, safe='/')}"
        )
        response = await self._request("HEAD", path, headers=self.headers())
        if response.status_code in (400, 404):
            # Supabase answers a missing object with 404 or with a 400 whose
            # JSON statusCode is 404. HEAD has no body to read, so both are
            # treated as missing; the caller still fails closed on any other
            # error.
            return None
        if response.is_error:
            raise StorageUnavailableError("object info failed")
        length = response.headers.get("content-length")
        try:
            byte_size = int(length) if length is not None else -1
        except ValueError as exc:
            raise StorageUnavailableError("object info had no size") from exc
        if byte_size < 0:
            raise StorageUnavailableError("object info had no size")
        return ObjectInfo(
            byte_size=byte_size,
            mime_type=response.headers.get("content-type"),
            etag=response.headers.get("etag"),
        )

    async def copy_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None:
        """Copy server-side; an existing destination is an idempotent retry.

        Media object keys are unique per media row, so a destination that
        already exists can only be a previous attempt at the same copy.
        """
        response = await self._request(
            "POST",
            "/storage/v1/object/copy",
            headers=self.headers(),
            json={
                "bucketId": source_bucket,
                "sourceKey": source_key,
                "destinationBucket": destination_bucket,
                "destinationKey": destination_key,
            },
        )
        if response.status_code == 409:
            return
        if response.is_error:
            raise StorageUnavailableError("object copy failed")

    async def delete_object(self, *, bucket: str, object_key: str) -> None:
        """Delete the object. An error is never treated as a successful delete.

        The multi-object delete endpoint returns HTTP 200 even when the key is
        absent, so a 404 here means the bucket (or route) is wrong. That must
        fail closed: silently accepting it during a public-to-private move
        could leave the public copy readable.
        """
        path = f"/storage/v1/object/{quote(bucket, safe='')}"
        response = await self._request(
            "DELETE",
            path,
            headers=self.headers(content_type="application/json"),
            json={"prefixes": [object_key]},
        )
        if response.is_error:
            raise StorageUnavailableError("object delete failed")

    def public_url(self, *, bucket: str, object_key: str) -> str:
        return (
            f"{self._base_url}/storage/v1/object/public/"
            f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        json: dict[str, object] | None = None,
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        try:
            if self._client is not None:
                return await self._client.request(
                    method, url, headers=headers, json=json
                )
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                return await client.request(
                    method, url, headers=headers, json=json
                )
        except httpx.HTTPError as exc:
            raise StorageUnavailableError("storage unavailable") from exc


def _safe_payload(response: httpx.Response) -> dict[str, object]:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}
