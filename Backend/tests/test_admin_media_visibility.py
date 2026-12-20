from __future__ import annotations

from uuid import UUID

from sqlalchemy import text

from tests.admin_media_helpers import (
    MEDIA,
    create_media,
    staff_headers,
)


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
    assert api.storage.copy_calls[-1].source_bucket == "site-media"
    assert api.storage.copy_calls[-1].destination_bucket == "proof-evidence"
    assert api.storage.copy_calls[-1].source_key == media["object_key"]
    assert api.storage.delete_calls[-1].bucket == "site-media"
    assert api.storage.has_object("site-media", media["object_key"]) is False
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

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
    assert api.storage.copy_calls[-1].source_bucket == "proof-evidence"
    assert api.storage.copy_calls[-1].destination_bucket == "site-media"
    assert api.storage.delete_calls[-1].bucket == "proof-evidence"
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_public_to_private_object_info_failure_returns_503(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    api.storage.fail_next("head_object")

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    assert response.status_code == 503
    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "public"
    assert row.bucket == "site-media"
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_public_to_private_copy_failure_keeps_the_public_object(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    api.storage.fail_next("copy_object")

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "public"
    assert row.bucket == "site-media"
    assert row.deleted_at is None
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False
    actions = (
        await api.session.execute(
            text(
                "SELECT action FROM audit_log WHERE entity_type = 'media' "
                "ORDER BY created_at"
            )
        )
    ).scalars().all()
    assert actions == ["media.upload"]

async def test_public_to_private_delete_failure_discards_the_private_copy(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    api.storage.fail_next("delete_object")

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    assert response.status_code == 503
    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "public"
    assert row.bucket == "site-media"
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_public_to_private_commit_failure_restores_the_public_object(
    api, db_session, keypair, monkeypatch
) -> None:
    from app.features.media import lifecycle as media_service

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    state = {"fail": True}

    async def flaky_commit(session) -> None:
        if state["fail"]:
            raise RuntimeError("simulated commit failure")
        await session.commit()

    monkeypatch.setattr(media_service, "_commit", flaky_commit)

    failed = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    assert failed.status_code == 500

    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "public"
    assert row.bucket == "site-media"
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

    state["fail"] = False
    retry = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["visibility"] == "private"
    assert api.storage.has_object("site-media", media["object_key"]) is False
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

async def test_private_to_public_commit_failure_discards_the_public_copy(
    api, db_session, keypair, monkeypatch
) -> None:
    from app.features.media import lifecycle as media_service

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    moved = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    assert moved.status_code == 200, moved.text

    state = {"fail": True}

    async def flaky_commit(session) -> None:
        if state["fail"]:
            raise RuntimeError("simulated commit failure")
        await session.commit()

    monkeypatch.setattr(media_service, "_commit", flaky_commit)

    failed = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )
    assert failed.status_code == 500

    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "private"
    assert row.bucket == "proof-evidence"
    assert api.storage.has_object("site-media", media["object_key"]) is False
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

    state["fail"] = False
    retry = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["visibility"] == "public"
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_public_to_private_retry_after_the_public_copy_was_hidden(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.storage.copy_object(
        source_bucket="site-media",
        source_key=media["object_key"],
        destination_bucket="proof-evidence",
        destination_key=media["object_key"],
    )
    api.storage.objects.pop(("site-media", media["object_key"]))
    api.storage.copy_calls.clear()

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert api.storage.copy_calls == []
    assert response.json()["bucket"] == "proof-evidence"
    assert api.storage.has_object("site-media", media["object_key"]) is False
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

async def test_private_to_public_retry_after_the_public_copy_was_made(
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
    await api.storage.copy_object(
        source_bucket="proof-evidence",
        source_key=media["object_key"],
        destination_bucket="site-media",
        destination_key=media["object_key"],
    )
    api.storage.copy_calls.clear()

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert api.storage.copy_calls == []
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_public_to_private_commit_success_with_lost_ack_does_not_leak(
    api, db_session, keypair, monkeypatch
) -> None:
    """If the commit lands but the caller sees an error, do not restore public."""
    from app.features.media import lifecycle as media_service

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)

    async def commit_then_fail(session) -> None:
        await session.commit()
        raise RuntimeError("simulated lost commit acknowledgement")

    monkeypatch.setattr(media_service, "_commit", commit_then_fail)

    failed = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    assert failed.status_code == 500

    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "private"
    assert row.bucket == "proof-evidence"
    assert api.storage.has_object("site-media", media["object_key"]) is False
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

async def test_private_to_public_commit_success_with_lost_ack_keeps_public_copy(
    api, db_session, keypair, monkeypatch
) -> None:
    from app.core.config import get_settings
    from app.features.media import lifecycle as media_service
    from app.features.media.lifecycle import (
        REPAIR_OTHER_COPY_REMOVED,
        repair_media_storage,
    )

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )

    async def commit_then_fail(session) -> None:
        await session.commit()
        raise RuntimeError("simulated lost commit acknowledgement")

    monkeypatch.setattr(media_service, "_commit", commit_then_fail)

    failed = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )
    assert failed.status_code == 500

    row = (
        await api.session.execute(
            text(
                "SELECT visibility, bucket, deleted_at FROM media WHERE id = :id"
            ),
            {"id": UUID(media["id"])},
        )
    ).one()
    assert row.visibility == "public"
    assert row.bucket == "site-media"
    assert api.storage.has_object("site-media", media["object_key"]) is True

    outcome = await repair_media_storage(
        api.session, api.storage, get_settings(), UUID(media["id"])
    )
    assert outcome == REPAIR_OTHER_COPY_REMOVED
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_private_to_public_keeps_a_repairable_duplicate_when_cleanup_fails(
    api, db_session, keypair
) -> None:
    from app.core.config import get_settings
    from app.features.media.lifecycle import (
        REPAIR_OTHER_COPY_REMOVED,
        repair_media_storage,
    )

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    api.storage.fail_next("delete_object")

    response = await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "public"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is True

    outcome = await repair_media_storage(
        api.session, api.storage, get_settings(), UUID(media["id"])
    )

    assert outcome == REPAIR_OTHER_COPY_REMOVED
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_repair_restores_a_public_object_from_the_private_bucket(
    api, db_session, keypair
) -> None:
    from app.core.config import get_settings
    from app.features.media.lifecycle import REPAIR_RESTORED, repair_media_storage

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    api.storage.put_object(
        "proof-evidence",
        media["object_key"],
        mime_type="image/jpeg",
        byte_size=1024,
    )
    api.storage.objects.pop(("site-media", media["object_key"]))

    outcome = await repair_media_storage(
        api.session, api.storage, get_settings(), UUID(media["id"])
    )

    assert outcome == REPAIR_RESTORED
    assert api.storage.has_object("site-media", media["object_key"]) is True
    assert api.storage.has_object("proof-evidence", media["object_key"]) is False

async def test_repair_removes_a_public_copy_of_private_media(
    api, db_session, keypair
) -> None:
    from app.core.config import get_settings
    from app.features.media.lifecycle import (
        REPAIR_OTHER_COPY_REMOVED,
        repair_media_storage,
    )

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    await api.client.patch(
        f"{MEDIA}/{media['id']}",
        json={"visibility": "private"},
        headers=headers,
    )
    api.storage.put_object("site-media", media["object_key"])

    outcome = await repair_media_storage(
        api.session, api.storage, get_settings(), UUID(media["id"])
    )

    assert outcome == REPAIR_OTHER_COPY_REMOVED
    assert api.storage.has_object("site-media", media["object_key"]) is False

async def test_repair_reports_a_missing_object(
    api, db_session, keypair
) -> None:
    from app.core.config import get_settings
    from app.features.media.lifecycle import REPAIR_MISSING, repair_media_storage

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    media = await create_media(api, headers)
    api.storage.objects.pop(("site-media", media["object_key"]))

    outcome = await repair_media_storage(
        api.session, api.storage, get_settings(), UUID(media["id"])
    )

    assert outcome == REPAIR_MISSING
