"""P5.3 media slice: presigned uploads, metadata, visibility and signed URLs.

The suite uses a fake Storage adapter from ``tests.media_helpers``; nothing
here can reach a Supabase project. Tokens are minted locally. Audit assertions
check that object keys, filenames, signed URLs, alt text and the secret key
never reach an audit row.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text

from tests.auth_helpers import create_profile, mint_token

MEDIA = "/api/v1/admin/media"

UPLOADS = f"{MEDIA}/uploads"

PUBLIC_MAX = 10 * 1024 * 1024

PRIVATE_MAX = 20 * 1024 * 1024

def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}

async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
) -> tuple[UUID, dict[str, str]]:
    user_id = await create_profile(
        db_session,
        role=role,
        name=f"{role} user",
        last_seen_at=datetime.now(UTC),
    )
    return user_id, bearer(mint_token(private_key, sub=user_id, aal=aal))

def upload_payload(
    *,
    visibility: str = "public",
    mime_type: str = "image/jpeg",
    byte_size: int = 1024,
    alt_text: str | None = "A project screenshot",
    filename: str = "screenshot.jpg",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "filename": filename,
        "mime_type": mime_type,
        "byte_size": byte_size,
        "visibility": visibility,
    }
    if alt_text is not None:
        payload["alt_text"] = alt_text
    return payload

async def presign(api, headers, **overrides):
    response = await api.client.post(
        UPLOADS, json=upload_payload(**overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()

def complete_payload(
    uploaded: dict[str, Any],
    *,
    visibility: str = "public",
    mime_type: str = "image/jpeg",
    byte_size: int = 1024,
    alt_text: str | None = "A project screenshot",
    filename: str = "screenshot.jpg",
    checksum: str = "sha256:abc",
    width: int | None = 1200,
    height: int | None = 800,
) -> dict[str, Any]:
    return {
        "bucket": uploaded["bucket"],
        "object_key": uploaded["object_key"],
        "original_filename": filename,
        "mime_type": mime_type,
        "byte_size": byte_size,
        "checksum": checksum,
        "width": width,
        "height": height,
        "alt_text": alt_text,
        "visibility": visibility,
    }

async def create_media(
    api,
    headers,
    *,
    visibility: str = "public",
    mime_type: str = "image/jpeg",
    byte_size: int = 1024,
    alt_text: str | None = "A project screenshot",
    filename: str = "screenshot.jpg",
    width: int | None = 1200,
    height: int | None = 800,
) -> dict[str, Any]:
    uploaded = await presign(
        api,
        headers,
        visibility=visibility,
        mime_type=mime_type,
        byte_size=byte_size,
        alt_text=alt_text,
        filename=filename,
    )
    response = await api.client.post(
        MEDIA,
        json=complete_payload(
            uploaded,
            visibility=visibility,
            mime_type=mime_type,
            byte_size=byte_size,
            alt_text=alt_text,
            filename=filename,
            width=width,
            height=height,
        ),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()

async def attach_as_evidence(session, media_id: UUID) -> UUID:

    from app.db.ids import uuid7
    from tests.conftest import create_proof_item

    _, version_id = await create_proof_item(session)
    approval_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO approvals "
            "(id, proof_item_version_id, evidence_media_id, approved_by, approved_on) "
            "VALUES (:id, :version, :media, 'Client contact', CURRENT_DATE)"
        ),
        {"id": approval_id, "version": version_id, "media": media_id},
    )
    return approval_id
