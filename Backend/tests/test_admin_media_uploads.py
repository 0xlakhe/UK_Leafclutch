from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text

from tests.admin_media_helpers import (
    MEDIA,
    PRIVATE_MAX,
    PUBLIC_MAX,
    UPLOADS,
    complete_payload,
    presign,
    staff_headers,
    upload_payload,
)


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

async def test_complete_requires_the_uploaded_object(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    api.storage.objects.pop((uploaded["bucket"], uploaded["object_key"]))

    response = await api.client.post(
        MEDIA, json=complete_payload(uploaded), headers=headers
    )

    assert response.status_code == 422
    assert "object_key" in response.json()["error"]["fields"]
    assert (
        await api.session.scalar(
            text("SELECT count(*) FROM media WHERE object_key = :key"),
            {"key": uploaded["object_key"]},
        )
        == 0
    )

async def test_complete_rejects_a_mismatched_stored_size(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    api.storage.put_object(
        uploaded["bucket"], uploaded["object_key"], byte_size=4096
    )

    response = await api.client.post(
        MEDIA,
        json=complete_payload(uploaded, byte_size=1024),
        headers=headers,
    )

    assert response.status_code == 422
    assert "byte_size" in response.json()["error"]["fields"]
    assert not api.storage.has_object(
        uploaded["bucket"], uploaded["object_key"]
    )
    assert (
        await api.session.scalar(
            text("SELECT count(*) FROM media WHERE object_key = :key"),
            {"key": uploaded["object_key"]},
        )
        == 0
    )

async def test_complete_rejects_a_mismatched_stored_type(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    api.storage.put_object(
        uploaded["bucket"],
        uploaded["object_key"],
        mime_type="image/png",
        byte_size=1024,
    )

    response = await api.client.post(
        MEDIA, json=complete_payload(uploaded), headers=headers
    )

    assert response.status_code == 422
    assert "mime_type" in response.json()["error"]["fields"]
    assert not api.storage.has_object(
        uploaded["bucket"], uploaded["object_key"]
    )

async def test_complete_fails_closed_when_object_info_is_unavailable(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    api.storage.fail_next("head_object")

    response = await api.client.post(
        MEDIA, json=complete_payload(uploaded), headers=headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    assert (
        await api.session.scalar(
            text("SELECT count(*) FROM media WHERE object_key = :key"),
            {"key": uploaded["object_key"]},
        )
        == 0
    )

async def test_complete_fails_closed_when_a_mismatch_cannot_be_removed(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    uploaded = await presign(api, headers)
    api.storage.put_object(
        uploaded["bucket"], uploaded["object_key"], byte_size=4096
    )
    api.storage.fail_next("delete_object")

    response = await api.client.post(
        MEDIA, json=complete_payload(uploaded), headers=headers
    )

    assert response.status_code == 503
    assert (
        await api.session.scalar(
            text("SELECT count(*) FROM media WHERE object_key = :key"),
            {"key": uploaded["object_key"]},
        )
        == 0
    )
