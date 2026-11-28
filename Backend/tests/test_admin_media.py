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


async def test_presign_public_image_returns_scoped_upload(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    response = await api.client.post(
        UPLOADS, json=upload_payload(), headers=headers
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["bucket"] == "site-media"
    assert body["object_key"].startswith("/") is False
    assert body["object_key"].endswith(".jpg")
    assert body["method"] == "PUT"
    assert body["headers"]["content-type"] == "image/jpeg"
    assert "apikey" not in body["headers"]
    assert "authorization" not in body["headers"]
    assert body["upload_url"].startswith("https://storage.test/")
    assert "sb_secret_test" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"

    call = api.storage.upload_calls[-1]
    assert call.bucket == "site-media"
    assert call.object_key == body["object_key"]
    assert call.mime_type == "image/jpeg"
    assert call.byte_size == 1024

    expires_at = datetime.fromisoformat(body["expires_at"])
    remaining = (expires_at - datetime.now(UTC)).total_seconds()
    assert 7100 <= remaining <= 7210


async def test_presign_public_image_requires_alt_text(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        UPLOADS, json=upload_payload(alt_text=None), headers=headers
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "alt_text" in response.json()["error"]["fields"]
    assert api.storage.upload_calls == []


async def test_presign_rejects_unsupported_public_type(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    for mime_type in ("image/svg+xml", "text/html", "application/pdf"):
        response = await api.client.post(
            UPLOADS,
            json=upload_payload(mime_type=mime_type, filename="file"),
            headers=headers,
        )
        assert response.status_code == 422, mime_type
        assert "mime_type" in response.json()["error"]["fields"]
    assert api.storage.upload_calls == []


async def test_presign_rejects_oversize_public_image(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        UPLOADS,
        json=upload_payload(byte_size=PUBLIC_MAX + 1),
        headers=headers,
    )

    assert response.status_code == 422
    assert "byte_size" in response.json()["error"]["fields"]
    assert api.storage.upload_calls == []


async def test_presign_private_pdf_uses_private_bucket(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    response = await api.client.post(
        UPLOADS,
        json=upload_payload(
            visibility="private",
            mime_type="application/pdf",
            filename="evidence.pdf",
            alt_text=None,
        ),
        headers=headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["bucket"] == "proof-evidence"
    assert body["object_key"].endswith(".pdf")
    assert body["headers"]["content-type"] == "application/pdf"
    assert api.storage.upload_calls[-1].bucket == "proof-evidence"


async def test_presign_private_rejects_non_pdf_and_oversize(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    wrong_type = await api.client.post(
        UPLOADS,
        json=upload_payload(
            visibility="private", mime_type="image/png", alt_text=None
        ),
        headers=headers,
    )
    assert wrong_type.status_code == 422
    assert "mime_type" in wrong_type.json()["error"]["fields"]

    oversize = await api.client.post(
        UPLOADS,
        json=upload_payload(
            visibility="private",
            mime_type="application/pdf",
            byte_size=PRIVATE_MAX + 1,
            alt_text=None,
        ),
        headers=headers,
    )
    assert oversize.status_code == 422
    assert "byte_size" in oversize.json()["error"]["fields"]
    assert api.storage.upload_calls == []


async def test_media_routes_require_aal2(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, aal="aal1")

    response = await api.client.post(
        UPLOADS, json=upload_payload(), headers=headers
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"
    assert api.storage.upload_calls == []


async def test_media_routes_reject_anonymous(api) -> None:
    response = await api.client.post(UPLOADS, json=upload_payload())

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_storage_failure_returns_dependency_unavailable(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    from tests.media_helpers import storage_error

    _, headers = await staff_headers(db_session, private_key)
    api.storage.error = storage_error()

    response = await api.client.post(
        UPLOADS, json=upload_payload(), headers=headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"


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


async def test_complete_records_media_and_audits_id_and_visibility(
    api, db_session, keypair
) -> None:
    from sqlalchemy import text

    private_key, _ = keypair
    actor_id, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)

    response = await api.client.post(
        MEDIA, json=complete_payload(uploaded), headers=headers
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["bucket"] == "site-media"
    assert body["object_key"] == uploaded["object_key"]
    assert body["visibility"] == "public"
    assert body["uploader"] == {"id": str(actor_id), "name": "Admin user"}
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"

    rows = (
        await api.session.execute(
            text(
                "SELECT action, entity_id, summary, changes FROM audit_log "
                "WHERE entity_type = 'media' ORDER BY created_at"
            )
        )
    ).all()
    assert len(rows) == 1
    action, entity_id, summary, changes = rows[0]
    assert action == "media.upload"
    assert entity_id == UUID(body["id"])
    assert set(changes) == {"visibility"}
    assert changes["visibility"] == "public"

    serialised = f"{summary} {changes} {entity_id}"
    for private_value in (
        uploaded["object_key"],
        uploaded["upload_url"],
        "screenshot.jpg",
        "A project screenshot",
        "sb_secret_test",
    ):
        assert private_value not in serialised


async def test_complete_rejects_duplicate_object_key(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    payload = complete_payload(uploaded)

    first = await api.client.post(MEDIA, json=payload, headers=headers)
    second = await api.client.post(MEDIA, json=payload, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_state"
    assert "already" in second.json()["error"]["message"].lower()


async def test_complete_rejects_bucket_visibility_mismatch(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)

    wrong_bucket = await api.client.post(
        MEDIA,
        json={**complete_payload(uploaded), "bucket": "proof-evidence"},
        headers=headers,
    )
    assert wrong_bucket.status_code == 422
    assert "bucket" in wrong_bucket.json()["error"]["fields"]

    wrong_visibility = await api.client.post(
        MEDIA,
        json={**complete_payload(uploaded), "visibility": "private"},
        headers=headers,
    )
    assert wrong_visibility.status_code == 422
    assert (
        "bucket" in wrong_visibility.json()["error"]["fields"]
        or "mime_type" in wrong_visibility.json()["error"]["fields"]
    )


async def test_complete_requires_alt_text_for_public_images(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)

    response = await api.client.post(
        MEDIA,
        json=complete_payload(uploaded, alt_text=None),
        headers=headers,
    )

    assert response.status_code == 422
    assert "alt_text" in response.json()["error"]["fields"]


async def test_complete_rechecks_type_and_size(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)

    unsupported = await api.client.post(
        MEDIA,
        json=complete_payload(
            uploaded, mime_type="image/svg+xml", filename="logo.svg"
        ),
        headers=headers,
    )
    assert unsupported.status_code == 422
    assert "mime_type" in unsupported.json()["error"]["fields"]

    oversize = await api.client.post(
        MEDIA,
        json=complete_payload(uploaded, byte_size=PUBLIC_MAX + 1),
        headers=headers,
    )
    assert oversize.status_code == 422
    assert "byte_size" in oversize.json()["error"]["fields"]


async def test_complete_rejects_unknown_object_key(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)

    response = await api.client.post(
        MEDIA,
        json={**complete_payload(uploaded), "object_key": "../../etc/passwd.jpg"},
        headers=headers,
    )

    assert response.status_code == 422
    assert "object_key" in response.json()["error"]["fields"]


async def test_complete_records_private_pdf(api, db_session, keypair) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(db_session, private_key, role="Editor")
    uploaded = await presign(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
    )

    response = await api.client.post(
        MEDIA,
        json=complete_payload(
            uploaded,
            visibility="private",
            mime_type="application/pdf",
            filename="evidence.pdf",
            alt_text=None,
            width=None,
            height=None,
        ),
        headers=headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["bucket"] == "proof-evidence"
    assert body["visibility"] == "private"
    assert body["uploader"]["id"] == str(actor_id)
    assert body["width"] is None
    assert body["height"] is None
    assert body["alt_text"] is None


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
    from sqlalchemy import text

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


async def test_patch_updates_alt_text_and_audits_visibility_only(
    api, db_session, keypair
) -> None:
    from sqlalchemy import text

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    media = await create_media(api, headers)

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"alt_text": "A clearer description"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["alt_text"] == "A clearer description"
    assert response.json()["visibility"] == "public"
    assert response.headers["cache-control"] == "no-store"

    rows = (
        await api.session.execute(
            text(
                "SELECT action, summary, changes FROM audit_log "
                "WHERE entity_type = 'media' ORDER BY created_at"
            )
        )
    ).all()
    assert [row[0] for row in rows] == ["media.upload", "media.update"]
    assert rows[-1][2] == {"visibility": "public"}
    serialised = f"{rows[-1][1]} {rows[-1][2]}"
    assert "A clearer description" not in serialised
    assert media["object_key"] not in serialised


async def test_patch_rejects_blank_alt_text_for_a_public_image(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"alt_text": "   "},
        headers=headers,
    )

    assert response.status_code == 422
    assert "alt_text" in response.json()["error"]["fields"]


async def test_patch_rejects_unknown_and_deleted_media(
    api, db_session, keypair
) -> None:
    from sqlalchemy import text

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": UUID(media["id"])},
    )

    unknown = await api.client.patch(
        "/api/v1/admin/media/00000000-0000-0000-0000-000000000000",
        json={"alt_text": "Text"},
        headers=headers,
    )
    deleted = await api.client.patch(
        f"{MEDIA}/{media['id']}", json={"alt_text": "Text"}, headers=headers
    )

    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"
    assert deleted.status_code == 404


async def test_public_to_private_moves_the_object_and_changes_bucket(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["visibility"] == "private"
    assert body["bucket"] == "proof-evidence"
    assert body["alt_text"] == "A project screenshot"
    assert api.storage.move_calls[-1].source_bucket == "site-media"
    assert api.storage.move_calls[-1].destination_bucket == "proof-evidence"
    assert api.storage.move_calls[-1].source_key == media["object_key"]

    signed = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=headers
    )
    assert signed.status_code == 200
    assert api.storage.download_calls[-1].bucket == "proof-evidence"


async def test_private_to_public_moves_the_object_back(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["visibility"] == "public"
    assert response.json()["bucket"] == "site-media"
    assert api.storage.move_calls[-1].source_bucket == "proof-evidence"
    assert api.storage.move_calls[-1].destination_bucket == "site-media"


async def test_proof_evidence_can_never_be_made_public(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )
    await attach_as_evidence(api.session, UUID(media["id"]))

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public", "alt_text": "Evidence"},
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "media_in_use"
    assert api.storage.move_calls == []

    row = await api.session.execute(
        text("SELECT visibility FROM media WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    assert row.scalar_one() == "private"


async def test_private_pdf_without_approval_cannot_become_public(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"
    assert api.storage.move_calls == []


async def test_patch_requires_aal2(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, aal2_headers = await staff_headers(db_session, private_key)
    media = await create_media(api, aal2_headers)
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"alt_text": "Text"},
        headers=aal1_headers,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"


async def test_private_signed_url_is_short_lived_and_has_contract_shape(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    response = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["url"].startswith(
        "https://storage.test/storage/v1/object/sign/proof-evidence/"
    )
    assert "token=" in body["url"]
    assert "sb_secret_test" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    assert set(body) == {"url", "expires_at"}

    expires_at = datetime.fromisoformat(body["expires_at"])
    remaining = (expires_at - datetime.now(UTC)).total_seconds()
    assert 290 <= remaining <= 310
    assert api.storage.download_calls[-1].expires_in == 300
    assert api.storage.download_calls[-1].bucket == "proof-evidence"
    assert api.storage.download_calls[-1].object_key == media["object_key"]


async def test_private_signed_url_honours_expires_in(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    response = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url?expires_in=60", headers=headers
    )

    assert response.status_code == 200
    assert api.storage.download_calls[-1].expires_in == 60
    expires_at = datetime.fromisoformat(response.json()["expires_at"])
    remaining = (expires_at - datetime.now(UTC)).total_seconds()
    assert 50 <= remaining <= 70


async def test_private_signed_url_rejects_expiry_outside_the_contract(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    for expires_in in (10, 301):
        response = await api.client.get(
            f"{MEDIA}/{media['id']}/signed-url?expires_in={expires_in}",
            headers=headers,
        )
        assert response.status_code == 422, expires_in
        assert response.json()["error"]["code"] == "validation_error"
    assert api.storage.download_calls == []


async def test_public_media_returns_its_public_url(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    media = await create_media(api, headers)

    response = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["url"] == (
        "https://storage.test/storage/v1/object/public/site-media/"
        f"{media['object_key']}"
    )
    assert body["expires_at"] is None
    assert api.storage.download_calls == []
    assert api.storage.public_calls == [
        ("site-media", media["object_key"])
    ]


async def test_signed_url_returns_404_for_unknown_or_deleted_media(
    api, db_session, keypair
) -> None:
    from sqlalchemy import text

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": UUID(media["id"])},
    )

    unknown = await api.client.get(
        "/api/v1/admin/media/00000000-0000-0000-0000-000000000000/signed-url",
        headers=headers,
    )
    deleted = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=headers
    )

    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"
    assert deleted.status_code == 404
    assert api.storage.download_calls == []


async def test_signed_url_requires_aal2(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )

    response = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=aal1_headers
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"
    assert api.storage.download_calls == []


async def test_signed_url_storage_failure_returns_503(
    api, db_session, keypair
) -> None:
    from tests.media_helpers import storage_error

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
        width=None,
        height=None,
    )
    api.storage.error = storage_error()

    response = await api.client.get(
        f"{MEDIA}/{media['id']}/signed-url", headers=headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"


async def test_patch_rejects_null_visibility(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": None},
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_patch_updates_technical_metadata(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={
            "original_filename": "renamed.jpg",
            "width": 640,
            "height": 480,
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["original_filename"] == "renamed.jpg"
    assert body["width"] == 640
    assert body["height"] == 480

    cleared = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"width": None, "height": None},
        headers=headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["width"] is None
    assert cleared.json()["height"] is None

    rows = (
        await api.session.execute(
            text(
                "SELECT changes FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at"
            )
        )
    ).scalars()
    assert [row for row in rows][-1] == {"visibility": "public"}


async def test_patch_rejects_invalid_technical_metadata(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    for payload in (
        {"width": 0},
        {"height": -1},
        {"original_filename": "../escape.jpg"},
        {"original_filename": None},
    ):
        response = await api.client.patch(
            f"{MEDIA}/{media['id']}", json=payload, headers=headers
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_error"
