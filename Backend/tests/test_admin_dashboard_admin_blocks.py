from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import text

import app.features.dashboard.service as dashboard_service
from app.core.time import months_before
from app.db.ids import uuid7
from tests.admin_dashboard_helpers import (
    BASE,
    FROZEN_UTC,
    _approval,
    _freeze_london_today,
    _media,
    _project,
    _proof,
)
from tests.audit_helpers import create_audit_entry
from tests.auth_helpers import create_invite, create_profile
from tests.enquiry_helpers import create_enquiry, create_note, publish_privacy
from tests.test_admin_users import staff_headers


async def test_dashboard_approvals_boundaries_and_record_fields(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    today = _freeze_london_today(monkeypatch)
    assert today == date(2026, 7, 2)
    assert FROZEN_UTC.date() == date(2026, 7, 1)
    evidence_id = await _media(db_session, "private")

    project_id, approved_version_id, _ = await _project(
        db_session,
        draft_title="Approved project title",
    )
    assert approved_version_id is not None
    await db_session.execute(
        text(
            "INSERT INTO project_versions "
            "(id, project_id, version_number, title, client_need, work_done) "
            "VALUES (:id, :project, 2, 'Newer project draft', 'Need', 'Work')"
        ),
        {"id": uuid7(), "project": project_id},
    )
    today_project_approval = await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=10),
        expires_on=today,
        project_version_id=approved_version_id,
    )
    proof_id, proof_version_id, _ = await _proof(
        db_session, kind="testimonial"
    )
    assert proof_version_id is not None
    expiring_proof_approval = await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=10),
        expires_on=today + timedelta(days=14),
        proof_version_id=proof_version_id,
    )
    _, open_version_id, _ = await _project(
        db_session, draft_title="Open project"
    )
    assert open_version_id is not None
    await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today,
        expires_on=None,
        project_version_id=open_version_id,
    )
    _, later_version_id, _ = await _project(
        db_session, draft_title="Later project"
    )
    assert later_version_id is not None
    await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=10),
        expires_on=today + timedelta(days=15),
        project_version_id=later_version_id,
    )
    _, expired_version_id, _ = await _project(
        db_session, draft_title="Expired project"
    )
    assert expired_version_id is not None
    await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=60),
        expires_on=today - timedelta(days=1),
        project_version_id=expired_version_id,
    )
    _, future_version_id, _ = await _project(
        db_session, draft_title="Future project"
    )
    assert future_version_id is not None
    await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today + timedelta(days=1),
        expires_on=today + timedelta(days=10),
        project_version_id=future_version_id,
    )
    _, revoked_version_id, _ = await _proof(db_session, kind="logo")
    assert revoked_version_id is not None
    revoked_approval_id = await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=10),
        expires_on=today + timedelta(days=5),
        proof_version_id=revoked_version_id,
        revoked=True,
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    approvals = response.json()["approvals"]
    assert approvals["active"] == 4
    assert approvals["next_expiry"] == today.isoformat()
    assert approvals["expiring"] == [
        {
            "id": str(today_project_approval),
            "record_id": str(project_id),
            "record_title": "Approved project title",
            "record_kind": "Project approval",
            "expires_on": today.isoformat(),
            "days_left": 0,
        },
        {
            "id": str(expiring_proof_approval),
            "record_id": str(proof_id),
            "record_title": "testimonial",
            "record_kind": "Proof approval",
            "expires_on": (today + timedelta(days=14)).isoformat(),
            "days_left": 14,
        },
    ]
    assert approvals["expiring_window_days"] == 14
    assert str(revoked_approval_id) not in response.text
    assert "Client approval" not in response.text

async def test_dashboard_approvals_next_expiry_is_null_without_dated_active(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    today = _freeze_london_today(monkeypatch)
    evidence_id = await _media(db_session, "private")
    _, version_id, _ = await _project(
        db_session, draft_title="Open ended project"
    )
    assert version_id is not None
    await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today,
        expires_on=None,
        project_version_id=version_id,
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["approvals"] == {
        "active": 1,
        "next_expiry": None,
        "expiring": [],
        "expiring_window_days": 14,
    }

async def test_dashboard_approvals_expiring_order_and_uncapped(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    today = _freeze_london_today(monkeypatch)
    evidence_id = await _media(db_session, "private")
    specs = [
        ("00000000-0000-7000-8000-000000000007", 1),
        ("00000000-0000-7000-8000-000000000002", 1),
        ("00000000-0000-7000-8000-000000000005", 1),
        ("00000000-0000-7000-8000-000000000001", 14),
        ("00000000-0000-7000-8000-000000000004", 0),
        ("00000000-0000-7000-8000-000000000003", 2),
        ("00000000-0000-7000-8000-000000000006", 3),
    ]
    created_ids: dict[str, UUID] = {}
    for approval_suffix, offset in specs:
        approval_id = UUID(approval_suffix)
        _, version_id, _ = await _project(
            db_session, draft_title=f"Project for {offset}-{approval_suffix[-1]}"
        )
        assert version_id is not None
        await _approval(
            db_session,
            evidence_id=evidence_id,
            approved_on=today - timedelta(days=5),
            expires_on=today + timedelta(days=offset),
            project_version_id=version_id,
            approval_id=approval_id,
        )
        created_ids[approval_suffix] = approval_id

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    expiring = response.json()["approvals"]["expiring"]
    assert len(expiring) == 7
    assert [item["id"] for item in expiring] == [
        "00000000-0000-7000-8000-000000000004",
        "00000000-0000-7000-8000-000000000002",
        "00000000-0000-7000-8000-000000000005",
        "00000000-0000-7000-8000-000000000007",
        "00000000-0000-7000-8000-000000000003",
        "00000000-0000-7000-8000-000000000006",
        "00000000-0000-7000-8000-000000000001",
    ]
    assert [item["days_left"] for item in expiring] == [0, 1, 1, 1, 2, 3, 14]
    for item in expiring:
        assert item["days_left"] == (
            date.fromisoformat(item["expires_on"]) - today
        ).days

async def test_dashboard_media_counts_and_soft_deletes(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _media(
        db_session,
        "public",
        object_key="secret-public-object-key.png",
        original_filename="secret-public-filename.png",
    )
    await _media(db_session, "public")
    await _media(db_session, "private")
    await _media(
        db_session,
        "private",
        object_key="secret-private-object-key.pdf",
        original_filename="secret-private-filename.pdf",
    )
    await _media(db_session, "public", deleted=True)
    await _media(db_session, "private", deleted=True)

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["media"] == {"total": 4, "private": 2}
    assert "secret-public-object-key.png" not in response.text
    assert "secret-private-object-key.pdf" not in response.text
    assert "secret-public-filename.png" not in response.text
    assert "secret-private-filename.pdf" not in response.text
    assert "supabase" not in response.text.lower()

async def test_dashboard_enquiries_counts_oldest_and_privacy(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    privacy_version_id = await publish_privacy(db_session)
    now = datetime.now(UTC)
    new_one, _ = await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        name="Unique Enquiry Name",
        email="unique-enquiry@example.test",
        company="Unique Company Ltd",
        service_label="Unique service label",
        message="Unique private message body",
        status="New",
        created_at=now - timedelta(days=3, hours=1),
    )
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        name="Second Enquiry Name",
        email="second-enquiry@example.test",
        message="Second private message",
        status="New",
        created_at=now - timedelta(days=2),
    )
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        status="In progress",
        created_at=now - timedelta(days=10),
    )
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        status="In progress",
        created_at=now - timedelta(days=11),
    )
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        status="Closed",
        created_at=now - timedelta(days=20),
    )
    await create_note(
        db_session,
        new_one,
        author_id=admin_id,
        body="Unique internal note body",
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["enquiries"] == {
        "total": 5,
        "new": 2,
        "in_progress": 2,
        "closed": 1,
        "oldest_unanswered_days": 3,
    }
    for marker in (
        "Unique Enquiry Name",
        "unique-enquiry@example.test",
        "Unique Company Ltd",
        "Unique service label",
        "Unique private message body",
        "Unique internal note body",
    ):
        assert marker not in response.text

async def test_dashboard_enquiries_oldest_is_null_without_new(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    privacy_version_id = await publish_privacy(db_session)
    now = datetime.now(UTC)
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        status="In progress",
        created_at=now - timedelta(days=15),
    )
    await create_enquiry(
        db_session,
        privacy_version_id=privacy_version_id,
        status="Closed",
        created_at=now - timedelta(days=20),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["enquiries"] == {
        "total": 2,
        "new": 0,
        "in_progress": 1,
        "closed": 1,
        "oldest_unanswered_days": None,
    }

async def test_dashboard_staff_counts_and_pending_invites(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    now = datetime.now(UTC).replace(microsecond=0)
    _, headers = await staff_headers(
        db_session,
        private_key,
        role="Admin",
        mfa_enrolled_at=now,
    )
    await create_profile(
        db_session,
        role="Editor",
        mfa_enrolled_at=now,
        name="MFA Editor",
    )
    await create_profile(db_session, role="Admin", name="No MFA Admin")
    await create_profile(
        db_session,
        role="Editor",
        disabled=True,
        mfa_enrolled_at=now,
        name="Disabled Editor",
    )

    pending: list[tuple[datetime, UUID, str, str, str, datetime]] = []
    invite_specs = [
        ("newest@example.test", "Newest Invite", "Editor", 0),
        ("second@example.test", "Second Invite", "Admin", 1),
        ("third@example.test", "Third Invite", "Editor", 2),
        ("fourth@example.test", "Fourth Invite", "Editor", 3),
        ("fifth@example.test", "Fifth Invite", "Admin", 4),
        ("sixth@example.test", "Sixth Invite", "Editor", 5),
    ]
    for email, name, role, hours_ago in invite_specs:
        created_at = now - timedelta(hours=hours_ago)
        expires_at = created_at + timedelta(days=6)
        invite_id, _ = await create_invite(
            db_session,
            email=email,
            name=name,
            role=role,
            created_at=created_at,
            expires_at=expires_at,
        )
        pending.append((created_at, invite_id, name, email, role, expires_at))

    await create_invite(
        db_session,
        email="accepted@example.test",
        created_at=now - timedelta(hours=1),
        expires_at=now + timedelta(days=5),
        accepted_at=now,
    )
    await create_invite(
        db_session,
        email="revoked@example.test",
        created_at=now - timedelta(hours=1),
        expires_at=now + timedelta(days=5),
        revoked_at=now,
    )
    await create_invite(
        db_session,
        email="expired@example.test",
        created_at=now - timedelta(days=8),
        expires_at=now - timedelta(days=2),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    staff = response.json()["staff"]
    assert staff["active"] == 3
    assert staff["mfa_enrolled"] == 2
    expected_order = sorted(
        pending,
        key=lambda row: (row[0], str(row[1])),
        reverse=True,
    )
    assert staff["pending_invites"] == [
        {
            "id": str(invite_id),
            "name": name,
            "email": email,
            "role": role,
            "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        }
        for _, invite_id, name, email, role, expires_at in expected_order
    ]
    for item in staff["pending_invites"]:
        assert set(item) == {"id", "name", "email", "role", "expires_at"}
        assert "token_hash" not in item
    assert "accepted@example.test" not in response.text
    assert "revoked@example.test" not in response.text
    assert "expired@example.test" not in response.text

async def test_dashboard_activity_counts_window_and_boundaries(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    fixed_now = datetime.now(UTC).replace(microsecond=0)
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: fixed_now)
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=fixed_now,
    )
    actor_a = await create_profile(db_session, role="Editor", name="Actor A")
    actor_b = await create_profile(db_session, role="Editor", name="Actor B")
    actor_c = await create_profile(db_session, role="Editor", name="Actor C")
    actor_d = await create_profile(db_session, role="Editor", name="Actor D")
    actor_e = await create_profile(db_session, role="Editor", name="Actor E")
    actor_f = await create_profile(db_session, role="Editor", name="Actor F")

    await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=actor_a,
        created_at=fixed_now - timedelta(days=1),
    )
    await create_audit_entry(
        db_session,
        action="content.rollback",
        actor_user_id=actor_b,
        created_at=fixed_now - timedelta(days=2),
    )
    await create_audit_entry(
        db_session,
        action="content.create",
        actor_user_id=actor_a,
        created_at=fixed_now - timedelta(days=3),
    )
    await create_audit_entry(
        db_session,
        action="content.draft",
        actor_user_id=actor_b,
        created_at=fixed_now - timedelta(days=4),
    )
    await create_audit_entry(
        db_session,
        action="content.submit",
        actor_user_id=actor_c,
        created_at=fixed_now - timedelta(days=5),
    )
    await create_audit_entry(
        db_session,
        action="content.order",
        actor_user_id=actor_a,
        created_at=fixed_now - timedelta(days=6),
    )
    await create_audit_entry(
        db_session,
        action="content.unpublish",
        actor_user_id=None,
        created_at=fixed_now - timedelta(days=6, hours=1),
    )
    await create_audit_entry(
        db_session,
        action="content.delete",
        actor_user_id=None,
        created_at=fixed_now - timedelta(days=6, hours=2),
    )
    await create_audit_entry(
        db_session,
        action="content.submit",
        actor_user_id=actor_d,
        created_at=fixed_now - timedelta(days=7),
    )
    await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=actor_e,
        created_at=fixed_now - timedelta(days=7, seconds=1),
    )
    await create_audit_entry(
        db_session,
        action="approval.record",
        actor_user_id=actor_f,
        created_at=fixed_now - timedelta(minutes=30),
    )

    response = await api.client.get(
        BASE, headers=headers, params={"window_days": 7}
    )
    assert response.status_code == 200
    body = response.json()
    activity = body["activity"]
    assert activity["publishes"] == 2
    assert activity["edits"] == 2
    assert activity["contributors"] == 4
    assert datetime.fromisoformat(
        activity["last_change_at"].replace("Z", "+00:00")
    ) == fixed_now - timedelta(days=1)
    assert datetime.fromisoformat(
        body["generated_at"].replace("Z", "+00:00")
    ) == fixed_now

    one_day = await api.client.get(
        BASE, headers=headers, params={"window_days": 1}
    )
    assert one_day.status_code == 200
    short_activity = one_day.json()["activity"]
    assert short_activity["publishes"] == 1
    assert short_activity["edits"] == 0
    assert short_activity["contributors"] == 1
    assert datetime.fromisoformat(
        short_activity["last_change_at"].replace("Z", "+00:00")
    ) == fixed_now - timedelta(days=1)

async def test_dashboard_activity_last_change_null_and_submit(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    fixed_now = datetime.now(UTC).replace(microsecond=0)
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: fixed_now)
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=fixed_now,
    )
    await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=admin_id,
        created_at=fixed_now - timedelta(days=31),
    )
    await create_audit_entry(
        db_session,
        action="approval.record",
        actor_user_id=admin_id,
        created_at=fixed_now - timedelta(hours=1),
    )
    await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=admin_id,
        created_at=fixed_now + timedelta(hours=1),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["activity"] == {
        "publishes": 0,
        "edits": 0,
        "contributors": 0,
        "last_change_at": None,
    }

    await create_audit_entry(
        db_session,
        action="content.submit",
        actor_user_id=admin_id,
        created_at=fixed_now - timedelta(hours=2),
    )
    after_submit = await api.client.get(BASE, headers=headers)
    assert after_submit.status_code == 200
    activity = after_submit.json()["activity"]
    assert activity["publishes"] == 0
    assert activity["edits"] == 0
    assert activity["contributors"] == 1
    assert datetime.fromisoformat(
        activity["last_change_at"].replace("Z", "+00:00")
    ) == fixed_now - timedelta(hours=2)

async def test_dashboard_recent_activity_latest_cutoff_actor_and_privacy(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    fixed_now = datetime.now(UTC).replace(microsecond=0)
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: fixed_now)
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=fixed_now,
    )
    actor_id = await create_profile(
        db_session,
        role="Editor",
        name="Recent Actor",
        email="recent.actor@example.test",
    )
    cutoff = months_before(fixed_now, 12)

    first = await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=actor_id,
        summary="Recent publish summary",
        changes={"secret_change": "audit changes marker"},
        ip_address="203.0.113.9",
        user_agent="dashboard-agent",
        created_at=fixed_now - timedelta(hours=1),
    )
    second = await create_audit_entry(
        db_session,
        action="enquiry.status",
        actor_user_id=None,
        summary="Second recent summary",
        created_at=fixed_now - timedelta(hours=2),
    )
    third = await create_audit_entry(
        db_session,
        action="media.update",
        actor_user_id=actor_id,
        summary="Third recent summary",
        created_at=fixed_now - timedelta(hours=2),
    )
    fourth = await create_audit_entry(
        db_session,
        action="approval.record",
        actor_user_id=actor_id,
        summary="Fourth recent summary",
        created_at=fixed_now - timedelta(hours=3),
    )
    fifth = await create_audit_entry(
        db_session,
        action="content.submit",
        actor_user_id=None,
        summary="Fifth recent summary",
        created_at=fixed_now - timedelta(hours=4),
    )
    boundary = await create_audit_entry(
        db_session,
        action="content.draft",
        actor_user_id=None,
        summary="Cutoff boundary summary",
        created_at=cutoff,
    )
    old = await create_audit_entry(
        db_session,
        action="content.publish",
        actor_user_id=actor_id,
        summary="Too old summary marker",
        created_at=cutoff - timedelta(seconds=1),
    )
    records = [
        (fixed_now - timedelta(hours=1), first),
        (fixed_now - timedelta(hours=2), second),
        (fixed_now - timedelta(hours=2), third),
        (fixed_now - timedelta(hours=3), fourth),
        (fixed_now - timedelta(hours=4), fifth),
        (cutoff, boundary),
    ]
    expected = sorted(
        records,
        key=lambda pair: (pair[0], str(pair[1])),
        reverse=True,
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    recent = response.json()["recent_activity"]
    assert len(recent) == 5
    assert [item["id"] for item in recent] == [
        str(item_id) for _, item_id in expected[:5]
    ]
    assert str(boundary) not in {
        item["id"] for item in recent
    }
    for item in recent:
        assert set(item) == {"id", "summary", "actor", "created_at"}
    by_id = {item["id"]: item for item in recent}
    assert by_id[str(first)]["actor"] == "Recent Actor"
    assert by_id[str(second)]["actor"] is None
    assert by_id[str(fifth)]["actor"] is None
    assert str(boundary) not in response.text
    assert str(old) not in response.text
    assert "Too old summary marker" not in response.text
    assert "audit changes marker" not in response.text
    assert "secret_change" not in response.text
    assert "203.0.113.9" not in response.text
    assert "dashboard-agent" not in response.text
    assert "recent.actor@example.test" not in response.text

async def test_dashboard_recent_activity_excludes_rows_before_retention_cutoff(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    fixed_now = datetime.now(UTC).replace(microsecond=0)
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: fixed_now)
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=fixed_now,
    )
    cutoff = months_before(fixed_now, 12)
    await create_audit_entry(
        db_session,
        action="content.publish",
        summary="Old outside retention",
        created_at=cutoff - timedelta(days=1),
    )
    await create_audit_entry(
        db_session,
        action="content.draft",
        summary="One second outside retention",
        created_at=cutoff - timedelta(seconds=1),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.json()["recent_activity"] == []
    assert "Old outside retention" not in response.text
    assert "One second outside retention" not in response.text

    boundary_id = await create_audit_entry(
        db_session,
        action="content.draft",
        summary="Exactly at cutoff",
        created_at=cutoff,
    )
    boundary_response = await api.client.get(BASE, headers=headers)
    assert boundary_response.status_code == 200
    assert boundary_response.json()["recent_activity"] == [
        {
            "id": str(boundary_id),
            "summary": "Exactly at cutoff",
            "actor": None,
            "created_at": cutoff.isoformat().replace("+00:00", "Z"),
        }
    ]
