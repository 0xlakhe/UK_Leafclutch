"""Admin invite administration: create, list, resend and revoke."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import text

from tests.auth_helpers import create_invite, create_profile
from tests.test_admin_users import staff_headers

ADMIN = "/api/v1/admin/users/invites"
TOKEN_IN_LINK = re.compile(r"token=([A-Za-z0-9_-]+)")


async def invite_row(db_session, invite_id: UUID):
    return (
        await db_session.execute(
            text(
                "SELECT email, name, role, token_hash, invited_by_user_id, "
                "created_at, expires_at, accepted_at, revoked_at "
                "FROM invites WHERE id = :id"
            ),
            {"id": invite_id},
        )
    ).one()


async def latest_outbox(db_session):
    return (
        await db_session.execute(
            text(
                "SELECT kind, recipient, text_body, template_data::text AS template_data "
                "FROM email_outbox ORDER BY created_at DESC, id DESC LIMIT 1"
            )
        )
    ).one()


async def invite_audit(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_id, summary, changes::text AS changes "
                "FROM audit_log WHERE action = 'auth.invite' ORDER BY created_at"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


def token_from_body(body: str) -> str:
    match = TOKEN_IN_LINK.search(body)
    assert match is not None, body
    return match.group(1)


async def test_invite_routes_reject_editor_and_aal1(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor = await staff_headers(db_session, private_key, role="Editor")
    _, aal1 = await staff_headers(db_session, private_key, aal="aal1")

    editor_response = await api.client.get(ADMIN, headers=editor)
    assert editor_response.status_code == 403
    assert editor_response.json()["error"]["code"] == "forbidden"

    aal1_response = await api.client.get(ADMIN, headers=aal1)
    assert aal1_response.status_code == 403
    assert aal1_response.json()["error"]["code"] == "mfa_required"


async def test_create_invite_queues_the_email_and_audits(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        ADMIN,
        headers=headers,
        json={
            "email": "New.Editor@example.org",
            "name": "New Editor",
            "role": "Editor",
        },
    )

    assert response.status_code == 201
    body = response.json()
    invite_id = body["id"]
    assert body == {
        "id": invite_id,
        "name": "New Editor",
        "email": "New.Editor@example.org",
        "role": "Editor",
        "expires_at": body["expires_at"],
        "accepted_at": None,
        "created_at": body["created_at"],
    }
    assert "token_hash" not in body

    row = await invite_row(db_session, UUID(invite_id))
    assert row.email == "New.Editor@example.org"
    assert row.name == "New Editor"
    assert row.role == "Editor"
    assert row.invited_by_user_id == admin_id
    assert row.accepted_at is None
    assert row.revoked_at is None
    assert row.expires_at - row.created_at == timedelta(days=7)

    outbox = await latest_outbox(db_session)
    assert outbox.kind == "staff_invite"
    assert outbox.recipient == "New.Editor@example.org"
    assert "/admin/accept-invite?token=" in outbox.text_body
    token = token_from_body(outbox.text_body)
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert row.token_hash != token
    assert json.loads(outbox.template_data)["invite_id"] == invite_id
    assert "New.Editor@example.org" not in outbox.template_data

    rows = await invite_audit(db_session)
    assert len(rows) == 1
    assert str(rows[0]["entity_id"]) == invite_id
    changes = json.loads(rows[0]["changes"])
    assert changes["role"] == "Editor"
    for forbidden in (token, "New.Editor@example.org", "New Editor"):
        assert forbidden not in rows[0]["summary"]
        assert forbidden not in rows[0]["changes"]
    # The Supabase invite email is never used; only the local outbox is written.
    assert api.admin.calls == []


async def test_create_invite_rejects_an_existing_profile(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    await create_profile(db_session, email="taken@example.org")

    response = await api.client.post(
        ADMIN,
        headers=headers,
        json={"email": "TAKEN@example.org", "name": "Taken", "role": "Editor"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_conflict"
    assert await db_session.scalar(
        text("SELECT count(*) FROM email_outbox")
    ) == 0
    assert await invite_audit(db_session) == []


async def test_create_invite_rejects_a_duplicate_pending_invite(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    payload = {"email": "pending@example.org", "name": "Pending", "role": "Editor"}

    first = await api.client.post(ADMIN, headers=headers, json=payload)
    second = await api.client.post(ADMIN, headers=headers, json=payload)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_state"
    assert await db_session.scalar(text("SELECT count(*) FROM invites")) == 1
    assert await db_session.scalar(
        text("SELECT count(*) FROM email_outbox")
    ) == 1


async def test_create_invite_validates_the_body(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    for payload in (
        {"email": "not-an-email", "name": "Name", "role": "Editor"},
        {"email": "valid@example.org", "name": "  ", "role": "Editor"},
        {"email": "valid@example.org", "name": "Bad\x00Name", "role": "Editor"},
        {
            "email": "valid@example.org",
            "name": "Bad\r\nBcc: someone@example.org",
            "role": "Editor",
        },
        {"email": "valid@example.org", "name": "Bad\tName", "role": "Editor"},
        {"email": "valid@example.org", "name": "Name", "role": "Owner"},
        {"email": "valid@example.org", "name": "Name"},
    ):
        response = await api.client.post(ADMIN, headers=headers, json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_error"

    assert await db_session.scalar(text("SELECT count(*) FROM invites")) == 0


async def test_create_invite_accepts_a_normal_unicode_name(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    name = "Siobhán O'Connor 李"

    response = await api.client.post(
        ADMIN,
        headers=headers,
        json={"email": "unicode@example.org", "name": name, "role": "Editor"},
    )

    assert response.status_code == 201
    assert response.json()["name"] == name
    row = await invite_row(db_session, UUID(response.json()["id"]))
    assert row.name == name
    outbox = await latest_outbox(db_session)
    assert f"Hello {name}," in outbox.text_body


async def test_create_invite_trims_before_length_bounds(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    max_name = "A" * 200

    response = await api.client.post(
        ADMIN,
        headers=headers,
        json={
            "email": "padded@example.org",
            "name": max_name + " ",
            "role": "Editor",
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()["name"] == max_name
    row = await invite_row(db_session, UUID(response.json()["id"]))
    assert row.name == max_name

    for invalid_name in ("A" * 201, "A" * 201 + " ", "   "):
        invalid = await api.client.post(
            ADMIN,
            headers=headers,
            json={
                "email": "invalid@example.org",
                "name": invalid_name,
                "role": "Editor",
            },
        )
        assert invalid.status_code == 422, invalid_name
        assert invalid.json()["error"]["code"] == "validation_error"
        assert "name" in invalid.json()["error"]["fields"]


async def test_invite_list_derives_the_contract_statuses(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    now = datetime.now(UTC)
    pending_id, _ = await create_invite(db_session, email="pending@example.org")
    accepted_id, _ = await create_invite(
        db_session, email="accepted@example.org", accepted_at=now
    )
    expired_id, _ = await create_invite(
        db_session,
        email="expired@example.org",
        created_at=now - timedelta(days=8),
        expires_at=now - timedelta(days=1),
    )
    revoked_id, _ = await create_invite(
        db_session, email="revoked@example.org", revoked_at=now
    )

    default = await api.client.get(ADMIN, headers=headers)
    assert default.status_code == 200
    assert [item["id"] for item in default.json()["items"]] == [str(pending_id)]

    for status, expected in (
        ("pending", pending_id),
        ("accepted", accepted_id),
        ("expired", expired_id),
        ("revoked", revoked_id),
    ):
        response = await api.client.get(
            ADMIN, headers=headers, params={"status": status}
        )
        assert response.status_code == 200, status
        assert [item["id"] for item in response.json()["items"]] == [
            str(expected)
        ], status

    listed = (await api.client.get(ADMIN, headers=headers)).json()["items"]
    for item in listed:
        assert set(item) == {
            "id",
            "email",
            "name",
            "role",
            "expires_at",
            "created_at",
            "invited_by",
        }
        assert "token_hash" not in item


async def test_invite_list_q_matches_name_or_email(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    alpha_id, _ = await create_invite(
        db_session,
        email="alpha@example.org",
        name="Alpha Person",
        invited_by_user_id=admin_id,
    )
    await create_invite(
        db_session, email="beta@other.org", name="Beta Person",
        invited_by_user_id=admin_id,
    )

    by_name = await api.client.get(ADMIN, headers=headers, params={"q": "ALPHA"})
    assert [item["id"] for item in by_name.json()["items"]] == [str(alpha_id)]

    by_email = await api.client.get(
        ADMIN, headers=headers, params={"q": "BETA@OTHER"}
    )
    assert [item["id"] for item in by_email.json()["items"]] == [
        str(await db_session.scalar(text("SELECT id FROM invites WHERE name = 'Beta Person'")))
    ]

    wildcard = await api.client.get(ADMIN, headers=headers, params={"q": "%"})
    assert wildcard.json()["items"] == []

    item = by_name.json()["items"][0]
    assert item["invited_by"] == {"id": str(admin_id), "name": "Test user"}


async def test_invite_list_paginates(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    for index in range(3):
        await create_invite(db_session, email=f"page{index}@example.org")

    first = await api.client.get(ADMIN, headers=headers, params={"limit": 2})
    body = first.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"] is not None

    second = await api.client.get(
        ADMIN,
        headers=headers,
        params={"limit": 2, "cursor": body["next_cursor"]},
    )
    second_body = second.json()
    assert second_body["next_cursor"] is None

    seen = [item["id"] for item in body["items"] + second_body["items"]]
    assert len(set(seen)) == 3


async def test_invite_list_validates_status_and_cursor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    bad_status = await api.client.get(
        ADMIN, headers=headers, params={"status": "sent"}
    )
    assert bad_status.status_code == 422

    bad_cursor = await api.client.get(
        ADMIN, headers=headers, params={"cursor": "nonsense"}
    )
    assert bad_cursor.status_code == 422
    assert "cursor" in bad_cursor.json()["error"]["fields"]


async def test_resend_reuses_the_invite_expiry(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    created = await api.client.post(
        ADMIN,
        headers=headers,
        json={"email": "resend@example.org", "name": "Resend", "role": "Editor"},
    )
    invite_id = created.json()["id"]
    before = await invite_row(db_session, UUID(invite_id))
    first_token = token_from_body((await latest_outbox(db_session)).text_body)

    response = await api.client.post(
        f"{ADMIN}/{invite_id}/resend", headers=headers
    )

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    after = await invite_row(db_session, UUID(invite_id))
    assert after.expires_at == before.expires_at
    assert after.created_at == before.created_at
    assert after.token_hash != before.token_hash
    second_token = token_from_body((await latest_outbox(db_session)).text_body)
    assert second_token != first_token
    assert after.token_hash == hashlib.sha256(second_token.encode()).hexdigest()
    assert await db_session.scalar(
        text("SELECT count(*) FROM email_outbox")
    ) == 2
    assert len(await invite_audit(db_session)) == 2
    assert api.admin.calls == []


async def test_resend_revokes_and_replaces_an_expired_invite(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    now = datetime.now(UTC)
    old_id, _ = await create_invite(
        db_session,
        email="expired@example.org",
        name="Expired",
        created_at=now - timedelta(days=8),
        expires_at=now - timedelta(days=1),
    )

    response = await api.client.post(f"{ADMIN}/{old_id}/resend", headers=headers)

    assert response.status_code == 202
    old = await invite_row(db_session, old_id)
    assert old.revoked_at is not None
    assert await db_session.scalar(text("SELECT count(*) FROM invites")) == 2
    replacement = (
        await db_session.execute(
            text(
                "SELECT id, email, name, role, created_at, expires_at "
                "FROM invites WHERE id <> :old"
            ),
            {"old": old_id},
        )
    ).one()
    assert replacement.email == "expired@example.org"
    assert replacement.name == "Expired"
    assert replacement.role == "Editor"
    assert replacement.expires_at - replacement.created_at == timedelta(days=7)
    assert replacement.expires_at > now
    outbox = await latest_outbox(db_session)
    assert token_from_body(outbox.text_body)
    assert len(await invite_audit(db_session)) == 2


async def test_resend_rejects_accepted_and_revoked_invites(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    now = datetime.now(UTC)
    accepted_id, _ = await create_invite(
        db_session, email="accepted@example.org", accepted_at=now
    )
    revoked_id, _ = await create_invite(
        db_session, email="revoked@example.org", revoked_at=now
    )

    for invite_id in (accepted_id, revoked_id):
        response = await api.client.post(
            f"{ADMIN}/{invite_id}/resend", headers=headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invalid_state"

    assert await db_session.scalar(
        text("SELECT count(*) FROM email_outbox")
    ) == 0


async def test_resend_unknown_invite_is_not_found(api, db_session, keypair) -> None:
    from uuid import uuid4

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(f"{ADMIN}/{uuid4()}/resend", headers=headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_revoke_marks_an_unaccepted_invite(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    invite_id, _ = await create_invite(db_session, email="revoke@example.org")

    response = await api.client.delete(f"{ADMIN}/{invite_id}", headers=headers)

    assert response.status_code == 204
    row = await invite_row(db_session, invite_id)
    assert row.revoked_at is not None
    rows = await invite_audit(db_session)
    assert len(rows) == 1
    assert json.loads(rows[0]["changes"])["action"] == "revoke"

    revoked = await api.client.get(
        ADMIN, headers=headers, params={"status": "revoked"}
    )
    assert [item["id"] for item in revoked.json()["items"]] == [str(invite_id)]

    repeat = await api.client.delete(f"{ADMIN}/{invite_id}", headers=headers)
    assert repeat.status_code == 204
    assert len(await invite_audit(db_session)) == 1


async def test_revoke_rejects_accepted_and_unknown_invites(
    api, db_session, keypair
) -> None:
    from uuid import uuid4

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    accepted_id, _ = await create_invite(
        db_session, email="accepted@example.org", accepted_at=datetime.now(UTC)
    )

    accepted = await api.client.delete(f"{ADMIN}/{accepted_id}", headers=headers)
    assert accepted.status_code == 409
    assert accepted.json()["error"]["code"] == "invalid_state"

    unknown = await api.client.delete(f"{ADMIN}/{uuid4()}", headers=headers)
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"


async def test_invite_list_never_returns_the_token_hash(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    invite_id, token = await create_invite(db_session, email="secret@example.org")

    response = await api.client.get(
        ADMIN, headers=headers, params={"status": "pending"}
    )

    serialized = response.text
    assert str(invite_id) in serialized
    assert token not in serialized
    assert hashlib.sha256(token.encode()).hexdigest() not in serialized
    assert "token_hash" not in serialized


async def test_resend_invalidates_the_previous_token(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    created = await api.client.post(
        ADMIN,
        headers=headers,
        json={"email": "rotate@example.org", "name": "Rotate", "role": "Editor"},
    )
    invite_id = created.json()["id"]
    old_token = token_from_body((await latest_outbox(db_session)).text_body)

    assert (
        await api.client.get(f"/api/v1/auth/invites/{old_token}")
    ).status_code == 200
    assert (
        await api.client.post(f"{ADMIN}/{invite_id}/resend", headers=headers)
    ).status_code == 202

    response = await api.client.get(f"/api/v1/auth/invites/{old_token}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"

    new_token = token_from_body((await latest_outbox(db_session)).text_body)
    assert new_token != old_token
    assert (
        await api.client.get(f"/api/v1/auth/invites/{new_token}")
    ).status_code == 200
