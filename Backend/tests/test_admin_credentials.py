"""Admin-initiated password and TOTP factor reset through the Admin API."""

from __future__ import annotations

import json
import logging
from uuid import uuid4

from sqlalchemy import text

from app.services.supabase_admin import SupabaseAdminError
from tests.auth_helpers import create_profile
from tests.test_admin_users import staff_headers

ADMIN = "/api/v1/admin/users"
RECOVERY_LINK = (
    "https://test-project.supabase.co/auth/v1/verify?"
    "token=recovery-secret-token&type=recovery"
)


async def outbox_rows(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT kind, recipient, text_body, template_data::text AS template_data "
                "FROM email_outbox ORDER BY created_at"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def credential_audit(db_session) -> list[dict]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_id, summary, changes::text AS changes "
                "FROM audit_log WHERE action IN ('auth.password_reset', 'auth.mfa_reset') "
                "ORDER BY created_at"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def test_credential_resets_reject_editor_and_aal1(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, editor = await staff_headers(db_session, private_key, role="Editor")
    _, aal1 = await staff_headers(db_session, private_key, aal="aal1")
    target_id = await create_profile(db_session, role="Editor")

    for headers, code in ((editor, "forbidden"), (aal1, "mfa_required")):
        for suffix in ("password-reset", "mfa/reset"):
            response = await api.client.post(
                f"{ADMIN}/{target_id}/{suffix}", headers=headers
            )
            assert response.status_code == 403, suffix
            assert response.json()["error"]["code"] == code

    assert api.admin.recovery_emails == []
    assert api.admin.factor_lookups == []


async def test_password_reset_queues_the_recovery_link(
    api, db_session, keypair, caplog
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    target_id = await create_profile(
        db_session, role="Editor", email="reset@example.org"
    )
    api.admin.recovery_link = RECOVERY_LINK

    with caplog.at_level(logging.DEBUG):
        response = await api.client.post(
            f"{ADMIN}/{target_id}/password-reset", headers=headers
        )

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    assert api.admin.recovery_emails == ["reset@example.org"]
    assert api.admin.recovery_redirects == [
        "http://localhost:3000/admin/reset-password"
    ]
    [message] = await outbox_rows(db_session)
    assert message["kind"] == "staff_password_reset"
    assert message["recipient"] == "reset@example.org"
    assert RECOVERY_LINK in message["text_body"]
    assert json.loads(message["template_data"]) == {
        "user_id": str(target_id)
    }

    rows = await credential_audit(db_session)
    assert len(rows) == 1
    assert rows[0]["action"] == "auth.password_reset"
    assert str(rows[0]["entity_id"]) == str(target_id)
    assert json.loads(rows[0]["changes"]) == {"source": "admin"}
    assert str(admin_id) not in str(rows[0])

    for secret in (RECOVERY_LINK, "recovery-secret-token", "reset@example.org"):
        assert secret not in response.text
        assert secret not in rows[0]["summary"]
        assert secret not in rows[0]["changes"]
        assert secret not in caplog.text
    assert response.headers["cache-control"] == "no-store"


async def test_password_reset_for_unknown_profile_is_not_found(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        f"{ADMIN}/{uuid4()}/password-reset", headers=headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert api.admin.recovery_emails == []
    assert await outbox_rows(db_session) == []


async def test_password_reset_admin_failure_is_503_and_changes_nothing(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    target_id = await create_profile(db_session, role="Editor")
    api.admin.error_on_recovery = SupabaseAdminError("admin unavailable")

    response = await api.client.post(
        f"{ADMIN}/{target_id}/password-reset", headers=headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    assert await outbox_rows(db_session) == []
    assert await credential_audit(db_session) == []


async def test_mfa_reset_removes_every_totp_factor(api, db_session, keypair) -> None:
    from datetime import UTC, datetime

    private_key, _ = keypair
    admin_id, headers = await staff_headers(db_session, private_key)
    target_id = await create_profile(
        db_session,
        role="Editor",
        email="factor@example.org",
        mfa_enrolled_at=datetime.now(UTC),
    )
    factor_ids = [uuid4(), uuid4()]
    api.admin.factors[target_id] = factor_ids

    response = await api.client.post(
        f"{ADMIN}/{target_id}/mfa/reset", headers=headers
    )

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    assert api.admin.factor_lookups == [target_id]
    assert api.admin.deleted_factors == [
        (target_id, factor_id) for factor_id in factor_ids
    ]
    assert (
        await db_session.scalar(
            text("SELECT mfa_enrolled_at FROM users WHERE id = :id"),
            {"id": target_id},
        )
    ) is None

    rows = await credential_audit(db_session)
    assert len(rows) == 1
    assert rows[0]["action"] == "auth.mfa_reset"
    assert str(rows[0]["entity_id"]) == str(target_id)
    assert json.loads(rows[0]["changes"]) == {"factors_removed": 2}
    for factor_id in factor_ids:
        assert str(factor_id) not in response.text
        assert str(factor_id) not in rows[0]["changes"]
    assert "factor@example.org" not in rows[0]["changes"]
    assert str(admin_id) not in str(rows[0])


async def test_mfa_reset_without_factors_is_accepted(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    target_id = await create_profile(db_session, role="Editor")

    response = await api.client.post(
        f"{ADMIN}/{target_id}/mfa/reset", headers=headers
    )

    assert response.status_code == 202
    assert api.admin.deleted_factors == []
    [row] = await credential_audit(db_session)
    assert json.loads(row["changes"]) == {"factors_removed": 0}


async def test_mfa_reset_failure_is_503_and_keeps_enrolment(
    api, db_session, keypair
) -> None:
    from datetime import UTC, datetime

    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    enrolled_at = datetime.now(UTC)
    target_id = await create_profile(
        db_session, role="Editor", mfa_enrolled_at=enrolled_at
    )
    api.admin.error_on_factors = SupabaseAdminError("admin unavailable")

    response = await api.client.post(
        f"{ADMIN}/{target_id}/mfa/reset", headers=headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
    assert (
        await db_session.scalar(
            text("SELECT mfa_enrolled_at FROM users WHERE id = :id"),
            {"id": target_id},
        )
    ) == enrolled_at
    assert await credential_audit(db_session) == []


async def test_mfa_reset_unknown_profile_is_not_found(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)

    response = await api.client.post(
        f"{ADMIN}/{uuid4()}/mfa/reset", headers=headers
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert api.admin.factor_lookups == []
