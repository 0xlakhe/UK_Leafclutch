"""Admin staff lifecycle: listing, reading and the role/MFA gate."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import event, text

from app.adapters.supabase_admin import SupabaseAdminError
from tests.auth_helpers import create_profile, mint_token

ADMIN = "/api/v1/admin/users"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
    disabled: bool = False,
    last_seen_at: datetime | None = None,
    mfa_enrolled_at: datetime | None = None,
):
    user_id = await create_profile(
        db_session,
        role=role,
        disabled=disabled,
        last_seen_at=last_seen_at or datetime.now(UTC),
        mfa_enrolled_at=mfa_enrolled_at,
    )
    token = mint_token(private_key, sub=user_id, aal=aal)
    return user_id, bearer(token)


async def add_sessions(db_session, user_id: UUID, count: int = 2) -> None:
    for _ in range(count):
        await db_session.execute(
            text("INSERT INTO auth.sessions (user_id) VALUES (:id)"),
            {"id": user_id},
        )


async def session_count(db_session, user_id: UUID) -> int:
    return await db_session.scalar(
        text("SELECT count(*) FROM auth.sessions WHERE user_id = :id"),
        {"id": user_id},
    )


async def user_audit(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, summary, changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'user.%' ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]



async def test_editor_cannot_list_staff(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")

    response = await api.client.get(ADMIN, headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_aal1_admin_must_verify_the_second_factor(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, aal="aal1")

    response = await api.client.get(ADMIN, headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "mfa_required"


async def test_disabled_admin_is_rejected(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, disabled=True)

    response = await api.client.get(ADMIN, headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_admin_lists_staff_profiles(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")

    response = await api.client.get(ADMIN, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["next_cursor"] is None
    assert {item["id"] for item in body["items"]} == {
        str(admin_id),
        str(editor_id),
    }
    item = next(item for item in body["items"] if item["id"] == str(admin_id))
    assert item == {
        "id": str(admin_id),
        "name": "Test user",
        "email": item["email"],
        "role": "Admin",
        # The first aal2 request records enrolment, as GET /auth/me does.
        "mfa_enrolled_at": item["mfa_enrolled_at"],
        "last_sign_in_at": None,
        "last_seen_at": item["last_seen_at"],
        "disabled_at": None,
        "created_at": item["created_at"],
        "updated_at": item["updated_at"],
    }
    assert item["mfa_enrolled_at"] is not None
    assert item["last_seen_at"] is not None
    assert "password_hash" not in item
    assert "totp_secret" not in item
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]


async def test_admin_list_paginates_newest_first(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    other_ids = {
        await create_profile(db_session, role="Editor") for _ in range(2)
    }

    first = await api.client.get(ADMIN, headers=headers, params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"] is not None

    second = await api.client.get(
        ADMIN,
        headers=headers,
        params={"limit": 2, "cursor": first_body["next_cursor"]},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["next_cursor"] is None

    seen = [item["id"] for item in first_body["items"] + second_body["items"]]
    assert len(seen) == len(set(seen)) == 3
    assert set(seen) == {str(admin_id), *(str(item) for item in other_ids)}

    keys = [
        (item["created_at"], item["id"])
        for item in first_body["items"] + second_body["items"]
    ]
    assert keys == sorted(keys, reverse=True)


async def test_admin_reads_one_staff_profile(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session, role="Editor", name="Editor Name", email="editor@example.org"
    )

    response = await api.client.get(f"{ADMIN}/{editor_id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(editor_id)
    assert body["name"] == "Editor Name"
    assert body["email"] == "editor@example.org"
    assert body["role"] == "Editor"
    assert body["disabled_at"] is None
    assert set(body) == {
        "id",
        "name",
        "email",
        "role",
        "mfa_enrolled_at",
        "last_sign_in_at",
        "last_seen_at",
        "disabled_at",
        "created_at",
        "updated_at",
    }


async def test_unknown_staff_profile_is_not_found(api, db_session, keypair) -> None:
    from uuid import uuid4

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.get(f"{ADMIN}/{uuid4()}", headers=headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_admin_routes_require_a_token(api) -> None:
    response = await api.client.get(ADMIN)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_invalid_cursor_is_a_validation_error(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.get(
        ADMIN, headers=headers, params={"cursor": "not-a-cursor"}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "cursor" in body["error"]["fields"]


async def test_admin_promotes_an_editor_and_audits_it(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session, role="Editor", email="editor@example.org"
    )

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"role": "Admin"}
    )

    assert response.status_code == 200
    assert response.json()["role"] == "Admin"
    assert (
        await db_session.scalar(
            text("SELECT role FROM users WHERE id = :id"), {"id": editor_id}
        )
    ) == "Admin"
    rows = await user_audit(db_session)
    assert [(row["action"], row["summary"]) for row in rows] == [
        ("user.role_change", "Staff role changed.")
    ]
    changes = json.loads(rows[0]["changes"])
    assert changes == {"from": "Editor", "to": "Admin"}
    assert "editor@example.org" not in rows[0]["summary"] + rows[0]["changes"]


async def test_admin_demotes_another_admin(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    other_admin_id = await create_profile(db_session, role="Admin")

    response = await api.client.patch(
        f"{ADMIN}/{other_admin_id}", headers=headers, json={"role": "Editor"}
    )

    assert response.status_code == 200
    assert response.json()["role"] == "Editor"
    assert [row["action"] for row in await user_audit(db_session)] == [
        "user.role_change"
    ]


async def test_last_active_admin_cannot_be_demoted(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    response = await api.client.patch(
        f"{ADMIN}/{admin_id}", headers=headers, json={"role": "Editor"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_admin"
    assert (
        await db_session.scalar(
            text("SELECT role FROM users WHERE id = :id"), {"id": admin_id}
        )
    ) == "Admin"
    assert await user_audit(db_session) == []


async def test_last_active_admin_cannot_be_disabled(api, db_session, keypair) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    response = await api.client.patch(
        f"{ADMIN}/{admin_id}", headers=headers, json={"disabled": True}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_admin"
    assert (
        await db_session.scalar(
            text("SELECT disabled_at FROM users WHERE id = :id"), {"id": admin_id}
        )
    ) is None
    assert api.admin.banned == []
    assert await user_audit(db_session) == []


async def test_database_guard_is_the_final_last_admin_check(
    api, db_session, keypair, monkeypatch
) -> None:
    from app.features.users import service as admin_users

    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    async def pretend_another_admin_exists(*args, **kwargs):
        return True

    monkeypatch.setattr(
        admin_users, "_other_active_admin_exists", pretend_another_admin_exists
    )

    response = await api.client.patch(
        f"{ADMIN}/{admin_id}", headers=headers, json={"role": "Editor"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_admin"
    assert (
        await db_session.scalar(
            text("SELECT role FROM users WHERE id = :id"), {"id": admin_id}
        )
    ) == "Admin"


async def test_disabling_bans_the_user_and_deletes_sessions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")
    other_id = await create_profile(db_session, role="Editor")
    await add_sessions(db_session, editor_id, 2)
    await add_sessions(db_session, other_id, 1)

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"disabled": True}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["disabled_at"] is not None
    assert api.admin.banned == [editor_id]
    assert api.admin.unbanned == []
    assert await session_count(db_session, editor_id) == 0
    assert await session_count(db_session, other_id) == 1
    assert (
        await db_session.scalar(
            text("SELECT disabled_at FROM users WHERE id = :id"), {"id": editor_id}
        )
    ) is not None
    rows = await user_audit(db_session)
    assert [(row["action"], row["summary"]) for row in rows] == [
        ("user.disable", "Staff account disabled.")
    ]
    assert "editor" not in rows[0]["changes"].lower()


async def test_disabling_calls_the_session_revocation_function(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")
    await add_sessions(db_session, editor_id, 2)

    statements: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()))

    connection = db_session.bind.sync_connection
    event.listen(connection, "before_cursor_execute", capture)
    try:
        response = await api.client.patch(
            f"{ADMIN}/{editor_id}", headers=headers, json={"disabled": True}
        )
    finally:
        event.remove(connection, "before_cursor_execute", capture)

    assert response.status_code == 200
    assert any(
        "public.revoke_user_sessions" in statement for statement in statements
    )
    assert not any(
        statement.upper().startswith("DELETE FROM AUTH.SESSIONS")
        for statement in statements
    )
    assert await session_count(db_session, editor_id) == 0


async def test_enabling_clears_the_ban_and_disabled_at(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session, role="Editor", disabled=True, email="disabled@example.org"
    )

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"disabled": False}
    )

    assert response.status_code == 200
    assert response.json()["disabled_at"] is None
    assert api.admin.unbanned == [editor_id]
    assert api.admin.banned == []
    assert (
        await db_session.scalar(
            text("SELECT disabled_at FROM users WHERE id = :id"), {"id": editor_id}
        )
    ) is None
    rows = await user_audit(db_session)
    assert [(row["action"], row["summary"]) for row in rows] == [
        ("user.enable", "Staff account enabled.")
    ]
    assert "disabled@example.org" not in rows[0]["changes"]


async def test_disable_rolls_back_when_the_admin_api_fails(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")
    await add_sessions(db_session, editor_id, 1)
    api.admin.error_on_ban = SupabaseAdminError("ban failed")

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"disabled": True}
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    assert (
        await db_session.scalar(
            text("SELECT disabled_at FROM users WHERE id = :id"), {"id": editor_id}
        )
    ) is None
    assert await session_count(db_session, editor_id) == 1
    assert await user_audit(db_session) == []


async def test_role_change_and_disable_in_one_request(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    other_admin_id = await create_profile(db_session, role="Admin")

    response = await api.client.patch(
        f"{ADMIN}/{other_admin_id}",
        headers=headers,
        json={"role": "Editor", "disabled": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "Editor"
    assert body["disabled_at"] is not None
    rows = await user_audit(db_session)
    assert sorted(row["action"] for row in rows) == [
        "user.disable",
        "user.role_change",
    ]
    by_action = {row["action"]: row for row in rows}
    assert by_action["user.role_change"]["summary"] == "Staff role changed."
    assert json.loads(by_action["user.role_change"]["changes"]) == {
        "from": "Admin",
        "to": "Editor",
    }
    assert by_action["user.disable"]["summary"] == "Staff account disabled."
    assert json.loads(by_action["user.disable"]["changes"]) == {"disabled": True}


async def test_name_role_and_disable_commit_together_with_deterministic_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    other_admin_id = await create_profile(
        db_session,
        role="Admin",
        name="Old Admin Name",
        email="other.admin@example.org",
    )
    await add_sessions(db_session, other_admin_id, 1)

    response = await api.client.patch(
        f"{ADMIN}/{other_admin_id}",
        headers=headers,
        json={
            "name": "New Admin Name",
            "role": "Editor",
            "disabled": True,
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "New Admin Name"
    assert body["role"] == "Editor"
    assert body["disabled_at"] is not None
    assert api.admin.banned == [other_admin_id]
    assert await session_count(db_session, other_admin_id) == 0

    stored = (
        await db_session.execute(
            text(
                "SELECT name, role, disabled_at FROM users WHERE id = :id"
            ),
            {"id": other_admin_id},
        )
    ).one()
    assert stored.name == "New Admin Name"
    assert stored.role == "Editor"
    assert stored.disabled_at is not None

    rows = await user_audit(db_session)
    assert sorted(row["action"] for row in rows) == [
        "user.disable",
        "user.name_change",
        "user.role_change",
    ]
    assert all(
        row["summary"] in {
            "Staff role changed.",
            "Staff display name changed.",
            "Staff account disabled.",
        }
        for row in rows
    )
    by_action = {row["action"]: json.loads(row["changes"]) for row in rows}
    assert by_action["user.role_change"] == {"from": "Admin", "to": "Editor"}
    assert by_action["user.name_change"] == {}
    assert by_action["user.disable"] == {"disabled": True}
    serialised = " ".join(
        row["summary"] + row["changes"] for row in rows
    )
    for private_value in (
        "Old Admin Name",
        "New Admin Name",
        "other.admin@example.org",
    ):
        assert private_value not in serialised
    assert admin_id != other_admin_id


async def test_admin_renames_a_staff_profile_with_metadata_only_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session,
        role="Editor",
        name="Old Editor Name",
        email="old.editor@example.org",
    )
    await db_session.execute(
        text(
            "UPDATE users SET updated_at = now() - INTERVAL '1 hour' WHERE id = :id"
        ),
        {"id": editor_id},
    )
    old_updated = await db_session.scalar(
        text("SELECT updated_at FROM users WHERE id = :id"), {"id": editor_id}
    )
    assert old_updated is not None

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"name": "  José 🙂  "}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "José 🙂"
    assert body["email"] == "old.editor@example.org"
    assert body["role"] == "Editor"
    new_updated = datetime.fromisoformat(
        body["updated_at"].replace("Z", "+00:00")
    )
    assert new_updated > old_updated
    stored = await db_session.scalar(
        text("SELECT name FROM users WHERE id = :id"), {"id": editor_id}
    )
    assert stored == "José 🙂"

    row = (
        await db_session.execute(
            text(
                "SELECT action, entity_id, actor_user_id, summary, changes::text AS changes "
                "FROM audit_log WHERE action = 'user.name_change'"
            )
        )
    ).one()
    assert row.entity_id == editor_id
    assert row.actor_user_id == admin_id
    assert row.summary == "Staff display name changed."
    assert json.loads(row.changes) == {}
    serialised = " ".join(
        str(value) for value in (row.summary, row.changes, row.entity_id)
    )
    for private_value in ("Old Editor Name", "José 🙂", "old.editor@example.org"):
        assert private_value not in serialised

    audit_response = await api.client.get(
        "/api/v1/admin/audit",
        headers=headers,
        params={"entity_type": "user", "entity_id": str(editor_id)},
    )
    assert audit_response.status_code == 200
    entries = audit_response.json()["items"]
    name_entry = next(
        entry for entry in entries if entry["action"] == "user.name_change"
    )
    assert name_entry["changes"] == {}
    assert "Old Editor Name" not in audit_response.text
    assert "José 🙂" not in audit_response.text
    assert "old.editor@example.org" not in audit_response.text


async def test_name_change_trims_and_accepts_maximum_length(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session, role="Editor", name="Length Editor"
    )
    max_name = "A" * 200

    for raw_name, expected in (
        (max_name + " ", max_name),
        ("A" * 199 + "  ", "A" * 199),
        ("  " + max_name + "  ", max_name),
    ):
        response = await api.client.patch(
            f"{ADMIN}/{editor_id}",
            headers=headers,
            json={"name": raw_name},
        )

        assert response.status_code == 200
        assert response.json()["name"] == expected
        assert (
            await db_session.scalar(
                text("SELECT name FROM users WHERE id = :id"), {"id": editor_id}
            )
        ) == expected

    for invalid_name in ("A" * 201, "A" * 201 + " ", "   "):
        response = await api.client.patch(
            f"{ADMIN}/{editor_id}",
            headers=headers,
            json={"name": invalid_name},
        )
        assert response.status_code == 422, invalid_name
        assert response.json()["error"]["code"] == "validation_error"
        assert "name" in response.json()["error"]["fields"]


async def test_name_change_does_not_trigger_last_admin_guard(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)

    response = await api.client.patch(
        f"{ADMIN}/{admin_id}",
        headers=headers,
        json={"name": "Renamed Sole Admin"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Renamed Sole Admin"
    assert response.json()["role"] == "Admin"
    rows = await user_audit(db_session)
    assert [(row["action"], row["summary"]) for row in rows] == [
        ("user.name_change", "Staff display name changed.")
    ]
    assert json.loads(rows[0]["changes"]) == {}


async def test_name_noop_and_repeated_rename_write_no_extra_audit(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(
        db_session, role="Editor", name="Same Name"
    )

    noop = await api.client.patch(
        f"{ADMIN}/{editor_id}",
        headers=headers,
        json={"name": "  Same Name  "},
    )
    first = await api.client.patch(
        f"{ADMIN}/{editor_id}",
        headers=headers,
        json={"name": "New Name"},
    )
    repeated = await api.client.patch(
        f"{ADMIN}/{editor_id}",
        headers=headers,
        json={"name": "New Name"},
    )

    assert noop.status_code == 200
    assert first.status_code == 200
    assert repeated.status_code == 200
    assert first.json()["name"] == "New Name"
    assert repeated.json()["name"] == "New Name"
    rows = await user_audit(db_session)
    assert [row["action"] for row in rows] == ["user.name_change"]
    assert json.loads(rows[0]["changes"]) == {}


async def test_editor_and_aal1_cannot_change_a_display_name(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    editor_id, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    target_id = await create_profile(
        db_session, role="Editor", name="Protected Name"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )

    for headers in (editor_headers, aal1_headers):
        response = await api.client.patch(
            f"{ADMIN}/{target_id}", headers=headers, json={"name": "Changed"}
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == (
            "mfa_required" if headers is aal1_headers else "forbidden"
        )

    assert editor_id != target_id
    assert (
        await db_session.scalar(
            text("SELECT name FROM users WHERE id = :id"), {"id": target_id}
        )
    ) == "Protected Name"
    assert await user_audit(db_session) == []


async def test_patch_validates_the_body(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")

    for payload in ({}, {"role": "Owner"}, {"disabled": "yes"}):
        response = await api.client.patch(
            f"{ADMIN}/{editor_id}", headers=headers, json=payload
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_error"
        assert response.json()["error"]["fields"]

    invalid_names = (
        "",
        "   ",
        "Nul\x00Name",
        "Line\nBreak",
        "Tab\tName",
        "Del\x7fName",
        "x" * 201,
        123,
        None,
    )
    for name in invalid_names:
        response = await api.client.patch(
            f"{ADMIN}/{editor_id}", headers=headers, json={"name": name}
        )
        assert response.status_code == 422, name
        assert response.json()["error"]["code"] == "validation_error"
        assert "name" in response.json()["error"]["fields"], name

    extra = await api.client.patch(
        f"{ADMIN}/{editor_id}",
        headers=headers,
        json={"name": "Valid", "email": "extra@example.org"},
    )
    assert extra.status_code == 422
    assert extra.json()["error"]["code"] == "validation_error"
    assert "email" in extra.json()["error"]["fields"]

    assert await user_audit(db_session) == []


async def test_noop_patch_is_not_a_mutation(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor")

    response = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"role": "Editor"}
    )

    assert response.status_code == 200
    assert await user_audit(db_session) == []


async def test_idle_admin_session_is_rejected(api, db_session, keypair) -> None:
    from datetime import timedelta

    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        last_seen_at=datetime.now(UTC) - timedelta(hours=13),
    )

    response = await api.client.get(ADMIN, headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_idle"


async def test_repeated_disable_and_enable_are_noops(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    editor_id = await create_profile(db_session, role="Editor", disabled=True)
    active_id = await create_profile(db_session, role="Editor")

    enable = await api.client.patch(
        f"{ADMIN}/{active_id}", headers=headers, json={"disabled": False}
    )
    disable = await api.client.patch(
        f"{ADMIN}/{editor_id}", headers=headers, json={"disabled": True}
    )

    assert enable.status_code == 200
    assert disable.status_code == 200
    assert api.admin.unbanned == []
    assert api.admin.banned == []
    assert await user_audit(db_session) == []


async def test_patch_unknown_profile_is_not_found(api, db_session, keypair) -> None:
    from uuid import uuid4

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    for payload in ({"disabled": True}, {"name": "Ghost Name"}):
        response = await api.client.patch(
            f"{ADMIN}/{uuid4()}", headers=headers, json=payload
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
    assert api.admin.banned == []
