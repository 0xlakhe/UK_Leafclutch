"""App-managed invite lookup and acceptance."""

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text

from app.services.supabase_admin import SupabaseAdminError, SupabaseUserExistsError
from tests.auth_helpers import create_invite, create_profile

AUTH = "/api/v1/auth"
PASSWORD = "a-long-enough-password"


async def _invite_row(session, invite_id):
    return (
        await session.execute(
            text(
                "SELECT email, name, role, token_hash, accepted_at, "
                "accepted_by_user_id, revoked_at FROM invites WHERE id = :id"
            ),
            {"id": invite_id},
        )
    ).one()


def _iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


async def test_lookup_returns_the_public_invite_shape(api, db_session) -> None:
    invite_id, token = await create_invite(
        db_session, email="invitee@example.org", name="Invitee", role="Editor"
    )

    response = await api.client.get(f"{AUTH}/invites/{token}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(invite_id)
    assert body["name"] == "Invitee"
    assert body["email"] == "invitee@example.org"
    assert body["role"] == "Editor"
    assert body["accepted_at"] is None
    assert set(body) == {
        "id",
        "name",
        "email",
        "role",
        "expires_at",
        "accepted_at",
        "created_at",
    }
    assert _iso(body["expires_at"]) > _iso(body["created_at"])
    assert "token_hash" not in body


async def test_lookup_unknown_expired_and_revoked_invites(api, db_session) -> None:
    response = await api.client.get(f"{AUTH}/invites/{uuid4().hex}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"

    now = datetime.now(UTC)
    _, expired = await create_invite(
        db_session,
        email="expired@example.org",
        created_at=now - timedelta(days=8),
        expires_at=now - timedelta(days=1),
    )
    response = await api.client.get(f"{AUTH}/invites/{expired}")
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "not_found"

    _, revoked = await create_invite(
        db_session, email="revoked@example.org", revoked_at=now
    )
    response = await api.client.get(f"{AUTH}/invites/{revoked}")
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "not_found"


async def test_lookup_reports_an_accepted_invite(api, db_session) -> None:
    accepted_at = datetime.now(UTC) - timedelta(hours=1)
    _, token = await create_invite(
        db_session, email="accepted@example.org", accepted_at=accepted_at
    )

    response = await api.client.get(f"{AUTH}/invites/{token}")

    assert response.status_code == 200
    assert _iso(response.json()["accepted_at"]) == accepted_at


async def test_accept_creates_a_confirmed_profile_and_marks_the_invite(
    api, db_session
) -> None:
    invite_id, token = await create_invite(
        db_session, email="invitee@example.org", name="Invitee Name", role="Editor"
    )

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert response.status_code == 201
    body = response.json()
    user_id = body["user"]["id"]
    assert body["user"] == {
        "id": user_id,
        "name": "Invitee Name",
        "email": "invitee@example.org",
        "role": "Editor",
        "mfa_enrolled_at": None,
        "last_sign_in_at": None,
        "last_seen_at": None,
    }
    assert api.admin.calls == [
        {"email": "invitee@example.org", "password": PASSWORD}
    ]
    assert api.admin.deleted == []

    profile = (
        await db_session.execute(
            text("SELECT name, email, role FROM users WHERE id = :id"),
            {"id": user_id},
        )
    ).one()
    assert profile.name == "Invitee Name"
    assert profile.email == "invitee@example.org"
    assert profile.role == "Editor"

    invite = await _invite_row(db_session, invite_id)
    assert invite.accepted_at is not None
    assert str(invite.accepted_by_user_id) == user_id
    assert invite.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert invite.token_hash != token

    audit = (
        await db_session.execute(
            text(
                "SELECT action, actor_user_id, entity_type, entity_id, summary, "
                "changes::text AS changes FROM audit_log"
            )
        )
    ).all()
    assert [(row.action, row.entity_type) for row in audit] == [
        ("auth.invite_accept", "user")
    ]
    assert str(audit[0].actor_user_id) == user_id
    assert str(audit[0].entity_id) == user_id
    for forbidden in (token, PASSWORD, "invitee@example.org", "Invitee Name"):
        assert forbidden not in audit[0].summary
        assert forbidden not in audit[0].changes


async def test_accept_is_not_repeatable(api, db_session) -> None:
    _, token = await create_invite(db_session, email="invitee@example.org")

    first = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )
    second = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_state"
    assert len(api.admin.calls) == 1
    assert (
        await db_session.scalar(text("SELECT count(*) FROM users"))
    ) == 1
    assert (
        await db_session.scalar(
            text("SELECT count(*) FROM audit_log WHERE action = 'auth.invite_accept'")
        )
    ) == 1


async def test_accept_rejects_expired_revoked_accepted_and_unknown_invites(
    api, db_session
) -> None:
    now = datetime.now(UTC)
    cases = []

    _, expired = await create_invite(
        db_session,
        email="expired@example.org",
        created_at=now - timedelta(days=8),
        expires_at=now - timedelta(days=1),
    )
    cases.append((expired, 410))

    _, revoked = await create_invite(
        db_session, email="revoked@example.org", revoked_at=now
    )
    cases.append((revoked, 410))

    _, accepted = await create_invite(
        db_session, email="accepted@example.org", accepted_at=now
    )
    cases.append((accepted, 409))

    cases.append((uuid4().hex, 404))

    for token, status_code in cases:
        response = await api.client.post(
            f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
        )
        assert response.status_code == status_code, token
        assert response.json()["error"]["code"] in {"not_found", "invalid_state"}

    assert api.admin.calls == []
    assert (
        await db_session.scalar(text("SELECT count(*) FROM users"))
    ) == 0


async def test_accept_validates_the_password(api, db_session) -> None:
    _, token = await create_invite(db_session, email="invitee@example.org")

    for password in ("short", "x" * 129):
        response = await api.client.post(
            f"{AUTH}/invites/accept",
            json={"token": token, "password": password},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"

    assert api.admin.calls == []


async def test_accept_conflict_with_an_existing_profile_changes_nothing(
    api, db_session
) -> None:
    await create_profile(db_session, email="taken@example.org")
    invite_id, token = await create_invite(db_session, email="Taken@example.org")

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_conflict"
    assert api.admin.calls == []
    invite = await _invite_row(db_session, invite_id)
    assert invite.accepted_at is None
    assert (
        await db_session.scalar(text("SELECT count(*) FROM users"))
    ) == 1
    assert (
        await db_session.scalar(
            text("SELECT count(*) FROM audit_log WHERE action = 'auth.invite_accept'")
        )
    ) == 0


async def test_accept_supabase_failure_returns_503_and_keeps_the_invite(
    api, db_session
) -> None:
    invite_id, token = await create_invite(db_session, email="invitee@example.org")
    api.admin.error = SupabaseAdminError("admin unavailable")

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    invite = await _invite_row(db_session, invite_id)
    assert invite.accepted_at is None
    assert (
        await db_session.scalar(text("SELECT count(*) FROM users"))
    ) == 0
    assert (
        await db_session.scalar(text("SELECT count(*) FROM audit_log"))
    ) == 0


async def test_accept_maps_a_supabase_duplicate_to_invalid_state(
    api, db_session
) -> None:
    invite_id, token = await create_invite(db_session, email="invitee@example.org")
    api.admin.error = SupabaseUserExistsError("already registered")

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"
    invite = await _invite_row(db_session, invite_id)
    assert invite.accepted_at is None


async def test_accept_rolls_back_the_supabase_user_when_profile_insert_fails(
    api, db_session, monkeypatch
) -> None:
    _, token = await create_invite(db_session, email="invitee@example.org")

    async def fail_commit():
        from sqlalchemy.exc import IntegrityError

        raise IntegrityError("insert", {}, Exception("unique"))

    monkeypatch.setattr(db_session, "commit", fail_commit)

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_conflict"
    assert api.admin.deleted == [api.admin.created_user_id]


async def test_accept_audit_does_not_contain_the_raw_token(api, db_session) -> None:
    _, token = await create_invite(db_session, email="invitee@example.org")

    response = await api.client.post(
        f"{AUTH}/invites/accept", json={"token": token, "password": PASSWORD}
    )
    assert response.status_code == 201

    rows = (
        await db_session.execute(
            text("SELECT summary, changes::text AS changes FROM audit_log")
        )
    ).all()
    assert rows
    for row in rows:
        assert token not in row.summary
        assert token not in row.changes
