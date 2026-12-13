"""The Supabase Storage HTTP shape, checked without a network call."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.features.media.storage import (
    StorageUnavailableError,
    SupabaseStorageAdapter,
)

BASE_URL = "https://project.supabase.co"
SECRET = "sb_secret_test"


def adapter_with(handler) -> tuple[SupabaseStorageAdapter, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return (
        SupabaseStorageAdapter(
            base_url=BASE_URL, secret_key=SECRET, client=client
        ),
        client,
    )


async def test_signed_upload_uses_apikey_only_and_returns_an_absolute_url() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        return httpx.Response(
            200,
            json={
                "url": "/object/upload/sign/site-media/key.jpg?token=abc",
                "token": "abc",
            },
        )

    adapter, client = adapter_with(handler)
    try:
        signed = await adapter.create_signed_upload(
            bucket="site-media",
            object_key="key.jpg",
            mime_type="image/jpeg",
            byte_size=1024,
        )
    finally:
        await client.aclose()

    assert seen["method"] == "POST"
    assert seen["url"] == (
        f"{BASE_URL}/storage/v1/object/upload/sign/site-media/key.jpg"
    )
    assert seen["headers"]["apikey"] == SECRET
    assert seen["headers"]["content-type"] == "image/jpeg"
    assert "authorization" not in seen["headers"]
    assert signed.upload_url == (
        f"{BASE_URL}/storage/v1/object/upload/sign/site-media/key.jpg"
        "?token=abc"
    )
    assert signed.method == "PUT"
    assert signed.headers == {
        "content-type": "image/jpeg",
        "x-upsert": "false",
    }
    assert SECRET not in signed.upload_url
    assert SECRET not in json.dumps(signed.headers)
    remaining = (signed.expires_at - datetime.now(UTC)).total_seconds()
    assert 7100 <= remaining <= 7210


async def test_signed_download_posts_expiry_and_returns_an_absolute_url() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "signedURL": (
                    "/object/sign/proof-evidence/key.pdf?token=abc"
                )
            },
        )

    adapter, client = adapter_with(handler)
    try:
        url = await adapter.signed_download_url(
            bucket="proof-evidence", object_key="key.pdf", expires_in=300
        )
    finally:
        await client.aclose()

    assert seen["method"] == "POST"
    assert seen["url"] == (
        f"{BASE_URL}/storage/v1/object/sign/proof-evidence/key.pdf"
    )
    assert seen["headers"]["apikey"] == SECRET
    assert "authorization" not in seen["headers"]
    assert seen["body"] == {"expiresIn": 300}
    assert url == (
        f"{BASE_URL}/storage/v1/object/sign/proof-evidence/key.pdf"
        "?token=abc"
    )
    assert SECRET not in url


async def test_head_object_reports_size_and_type() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        return httpx.Response(
            200,
            headers={
                "content-length": "2048",
                "content-type": "image/jpeg",
                "etag": '"abc"',
            },
        )

    adapter, client = adapter_with(handler)
    try:
        info = await adapter.head_object(
            bucket="site-media", object_key="key.jpg"
        )
    finally:
        await client.aclose()

    assert seen["method"] == "HEAD"
    assert seen["url"] == f"{BASE_URL}/storage/v1/object/site-media/key.jpg"
    assert seen["headers"]["apikey"] == SECRET
    assert "authorization" not in seen["headers"]
    assert info is not None
    assert info.byte_size == 2048
    assert info.mime_type == "image/jpeg"
    assert info.etag == '"abc"'


async def test_head_object_returns_none_when_the_object_is_missing() -> None:
    adapter, client = adapter_with(lambda request: httpx.Response(404))
    try:
        info = await adapter.head_object(
            bucket="site-media", object_key="missing.jpg"
        )
    finally:
        await client.aclose()

    assert info is None


async def test_head_object_treats_a_400_missing_object_as_missing() -> None:
    """Supabase sometimes reports a missing object as HTTP 400, statusCode 404."""
    adapter, client = adapter_with(
        lambda request: httpx.Response(
            400,
            json={
                "statusCode": "404",
                "error": "not_found",
                "message": "Object not found",
            },
        )
    )
    try:
        info = await adapter.head_object(
            bucket="site-media", object_key="missing.jpg"
        )
    finally:
        await client.aclose()

    assert info is None


async def test_head_object_error_is_not_treated_as_missing() -> None:
    adapter, client = adapter_with(lambda request: httpx.Response(500))
    try:
        with pytest.raises(StorageUnavailableError):
            await adapter.head_object(
                bucket="site-media", object_key="key.jpg"
            )
    finally:
        await client.aclose()


async def test_copy_object_identifies_both_buckets() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": "Successfully copied"})

    adapter, client = adapter_with(handler)
    try:
        await adapter.copy_object(
            source_bucket="site-media",
            source_key="key.jpg",
            destination_bucket="proof-evidence",
            destination_key="key.jpg",
        )
    finally:
        await client.aclose()

    assert seen["url"] == f"{BASE_URL}/storage/v1/object/copy"
    assert seen["headers"]["apikey"] == SECRET
    assert "authorization" not in seen["headers"]
    assert seen["body"] == {
        "bucketId": "site-media",
        "sourceKey": "key.jpg",
        "destinationBucket": "proof-evidence",
        "destinationKey": "key.jpg",
    }


async def test_copy_object_treats_an_existing_destination_as_idempotent() -> None:
    adapter, client = adapter_with(lambda request: httpx.Response(409))
    try:
        await adapter.copy_object(
            source_bucket="site-media",
            source_key="key.jpg",
            destination_bucket="proof-evidence",
            destination_key="key.jpg",
        )
    finally:
        await client.aclose()


async def test_delete_object_posts_the_prefix() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=[])

    adapter, client = adapter_with(handler)
    try:
        await adapter.delete_object(bucket="proof-evidence", object_key="key.pdf")
    finally:
        await client.aclose()

    assert seen["method"] == "DELETE"
    assert seen["url"] == f"{BASE_URL}/storage/v1/object/proof-evidence"
    assert seen["headers"]["apikey"] == SECRET
    assert seen["body"] == {"prefixes": ["key.pdf"]}


async def test_delete_object_fails_closed_when_the_bucket_is_missing() -> None:
    adapter, client = adapter_with(lambda request: httpx.Response(404))
    try:
        with pytest.raises(StorageUnavailableError):
            await adapter.delete_object(
                bucket="proof-evidence", object_key="key.pdf"
            )
    finally:
        await client.aclose()


async def test_public_url_is_derived_from_the_project_url() -> None:
    adapter, client = adapter_with(
        lambda request: httpx.Response(500)
    )
    try:
        url = adapter.public_url(
            bucket="site-media", object_key="key.jpg"
        )
    finally:
        await client.aclose()

    assert url == (
        f"{BASE_URL}/storage/v1/object/public/site-media/key.jpg"
    )
    assert SECRET not in url


async def test_storage_errors_never_carry_the_response_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500, json={"message": f"secret {SECRET}"}
        )

    adapter, client = adapter_with(handler)
    try:
        with pytest.raises(StorageUnavailableError) as raised:
            await adapter.create_signed_upload(
                bucket="site-media",
                object_key="key.jpg",
                mime_type="image/jpeg",
                byte_size=1,
            )
    finally:
        await client.aclose()

    assert SECRET not in str(raised.value)
    assert "message" not in str(raised.value)
