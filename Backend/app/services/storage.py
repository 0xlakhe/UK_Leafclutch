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

    async def move_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None: ...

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

    async def move_object(
        self,
        *,
        source_bucket: str,
        source_key: str,
        destination_bucket: str,
        destination_key: str,
    ) -> None:
        response = await self._request(
            "POST",
            "/storage/v1/object/move",
            headers=self.headers(),
            json={
                "bucketId": source_bucket,
                "sourceKey": source_key,
                "destinationBucket": destination_bucket,
                "destinationKey": destination_key,
            },
        )
        if response.is_error:
            raise StorageUnavailableError("object move failed")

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
