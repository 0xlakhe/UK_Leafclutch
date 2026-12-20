from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text

from tests.admin_media_helpers import (
    MEDIA,
    attach_as_evidence,
    create_media,
    staff_headers,
)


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
    assert api.storage.copy_calls == []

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
    assert api.storage.copy_calls == []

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

async def test_media_list_is_newest_first_and_filters_by_search_and_visibility(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    first = await create_media(
        api, headers, filename="alpha.jpg", alt_text="Alpha screenshot"
    )
    second = await create_media(
        api, headers, filename="beta.jpg", alt_text="Beta screenshot"
    )
    third = await create_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="gamma.pdf",
        alt_text=None,
        width=None,
        height=None,
    )

    listed = await api.client.get(MEDIA, headers=headers)
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [
        third["id"],
        second["id"],
        first["id"],
    ]
    assert listed.json()["next_cursor"] is None
    assert set(listed.json()["items"][0]) == {
        "id",
        "bucket",
        "object_key",
        "original_filename",
        "mime_type",
        "byte_size",
        "width",
        "height",
        "checksum",
        "alt_text",
        "visibility",
        "uploader",
        "created_at",
        "deleted_at",
    }
    assert listed.headers["cache-control"] == "no-store"
    assert listed.headers["x-robots-tag"] == "noindex"

    search = await api.client.get(f"{MEDIA}?q=beta", headers=headers)
    assert [item["id"] for item in search.json()["items"]] == [second["id"]]

    private = await api.client.get(f"{MEDIA}?visibility=private", headers=headers)
    assert [item["id"] for item in private.json()["items"]] == [third["id"]]

    await api.session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": UUID(first["id"])},
    )
    live = await api.client.get(MEDIA, headers=headers)
    assert first["id"] not in {item["id"] for item in live.json()["items"]}

async def test_media_list_paginates_with_an_opaque_cursor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    first = await create_media(api, headers, filename="one.jpg")
    second = await create_media(api, headers, filename="two.jpg")

    page = await api.client.get(f"{MEDIA}?limit=1", headers=headers)
    assert page.status_code == 200, page.text
    assert [item["id"] for item in page.json()["items"]] == [second["id"]]
    cursor = page.json()["next_cursor"]
    assert cursor

    next_page = await api.client.get(
        f"{MEDIA}?limit=1&cursor={cursor}", headers=headers
    )
    assert next_page.status_code == 200, next_page.text
    assert [item["id"] for item in next_page.json()["items"]] == [first["id"]]
    assert next_page.json()["next_cursor"] is None

    invalid = await api.client.get(f"{MEDIA}?cursor=not-a-cursor", headers=headers)
    assert invalid.status_code == 422
    assert "cursor" in invalid.json()["error"]["fields"]

async def test_media_detail_returns_live_media_and_hides_unknown_or_deleted(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    actor_id, headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    media = await create_media(api, headers)

    detail = await api.client.get(f"{MEDIA}/{media['id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == media["id"]
    assert detail.json()["uploader"] == {
        "id": str(actor_id),
        "name": "Editor user",
    }
    assert detail.headers["cache-control"] == "no-store"

    unknown = await api.client.get(
        "/api/v1/admin/media/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"

    await api.session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": UUID(media["id"])},
    )
    deleted = await api.client.get(f"{MEDIA}/{media['id']}", headers=headers)
    assert deleted.status_code == 404
