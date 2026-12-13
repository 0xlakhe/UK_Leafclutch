"""Admin dashboard aggregate: role-aware counts, boundaries and no PII."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.db.ids import uuid7
from app.features.approvals.policy import london_today
from app.features.content.collections.registry import list_collection_adapters
from tests.audit_helpers import create_audit_entry
from tests.auth_helpers import create_invite, create_profile, mint_token
from tests.enquiry_helpers import create_enquiry, publish_privacy
from tests.test_admin_users import bearer, staff_headers

BASE = "/api/v1/admin/dashboard"


async def _faq(session, *, draft_state="draft", published=False, deleted=False):
    faq_id = uuid7()
    await session.execute(
        text("INSERT INTO faqs (id, draft_state) VALUES (:id, :state)"),
        {"id": faq_id, "state": draft_state},
    )
    if published:
        version_id = uuid7()
        await session.execute(
            text(
                "INSERT INTO faq_versions (id, faq_id, version_number, question, answer) "
                "VALUES (:id, :faq, 1, 'Question?', 'Answer.')"
            ),
            {"id": version_id, "faq": faq_id},
        )
        await session.execute(
            text("UPDATE faqs SET published_version_id = :v WHERE id = :id"),
            {"v": version_id, "id": faq_id},
        )
    if deleted:
        await session.execute(
            text("UPDATE faqs SET deleted_at = now() WHERE id = :id"),
            {"id": faq_id},
        )
    await session.flush()
    return faq_id


async def _media(session, visibility, *, deleted=False):
    media_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO media (id, bucket, object_key, original_filename, mime_type, "
            "byte_size, checksum, alt_text, visibility, deleted_at) VALUES "
            "(:id, :bucket, :key, :name, :mime, 10, 'abc', :alt, :vis, :deleted)"
        ),
        {
            "id": media_id,
            "bucket": "public" if visibility == "public" else "evidence",
            "key": f"{media_id.hex}.png" if visibility == "public" else f"{media_id.hex}.pdf",
            "name": "photo.png" if visibility == "public" else "evidence.pdf",
            "mime": "image/png" if visibility == "public" else "application/pdf",
            "alt": "Alt text" if visibility == "public" else None,
            "vis": visibility,
            "deleted": datetime.now(UTC) if deleted else None,
        },
    )
    await session.flush()
    return media_id


async def _project(session, title):
    project_id = uuid7()
    version_id = uuid7()
    await session.execute(
        text("INSERT INTO projects (id, slug) VALUES (:id, :slug)"),
        {"id": project_id, "slug": f"project-{project_id.hex}"},
    )
    await session.execute(
        text(
            "INSERT INTO project_versions (id, project_id, version_number, title, "
            "client_need, work_done) VALUES (:v, :p, 1, :title, 'Need', 'Work')"
        ),
        {"v": version_id, "p": project_id, "title": title},
    )
    await session.flush()
    return version_id


async def _proof(session, label):
    item_id = uuid7()
    version_id = uuid7()
    await session.execute(
        text("INSERT INTO proof_items (id, kind) VALUES (:id, 'figure')"),
        {"id": item_id},
    )
    await session.execute(
        text(
            "INSERT INTO proof_item_versions (id, proof_item_id, version_number, payload) "
            "VALUES (:v, :item, 1, CAST(:payload AS jsonb))"
        ),
        {
            "v": version_id,
            "item": item_id,
            "payload": json.dumps({"kind": "figure", "value": "9", "label": label}),
        },
    )
    await session.flush()
    return version_id


async def _approval(session, evidence_id, *, approved_on, expires_on, revoked=False,
                    project_version_id=None, proof_version_id=None):
    approval_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO approvals (id, project_version_id, proof_item_version_id, "
            "evidence_media_id, approved_by, approved_on, expires_on, revoked_at) VALUES "
            "(:id, :project, :proof, :evidence, 'Client contact', :approved, :expires, :revoked)"
        ),
        {
            "id": approval_id,
            "project": project_version_id,
            "proof": proof_version_id,
            "evidence": evidence_id,
            "approved": approved_on,
            "expires": expires_on,
            "revoked": datetime.now(UTC) if revoked else None,
        },
    )
    await session.flush()
    return approval_id


async def test_dashboard_requires_staff_aal2(api, db_session, keypair) -> None:
    private_key, _ = keypair

    anonymous = await api.client.get(BASE)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "invalid_token"

    outsider = mint_token(private_key, sub=uuid7())
    nonstaff = await api.client.get(BASE, headers=bearer(outsider))
    assert nonstaff.status_code == 403
    assert nonstaff.json()["error"]["code"] == "forbidden"

    _, aal1_headers = await staff_headers(db_session, private_key, aal="aal1")
    aal1 = await api.client.get(BASE, headers=aal1_headers)
    assert aal1.status_code == 403
    assert aal1.json()["error"]["code"] == "mfa_required"


async def test_dashboard_editor_gets_null_admin_sections(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session, private_key, role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )

    response = await api.client.get(BASE, headers=headers)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Robots-Tag"] == "noindex"
    assert response.headers["X-Request-ID"]
    body = response.json()
    assert body["enquiries"] is None
    assert body["staff"] is None
    assert body["audit"] is None
    assert body["content"]["totals"]["items"] >= 0
    assert body["approvals"]["expiring"] == []
    assert body["media"]["total"] >= 0
    assert body["expiry_window_days"] == 30
    assert [c["collection"] for c in body["content"]["collections"]] == [
        adapter.name for adapter in list_collection_adapters()
    ]


async def test_dashboard_empty_database(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )

    response = await api.client.get(BASE, headers=headers)

    assert response.status_code == 200
    body = response.json()
    generated = datetime.fromisoformat(body["generated_at"].replace("Z", "+00:00"))
    assert abs((datetime.now(UTC) - generated).total_seconds()) < 60
    fixed = {"page-sections", "legal-pages", "site-settings"}
    for collection in body["content"]["collections"]:
        if collection["collection"] not in fixed:
            assert collection == {
                "collection": collection["collection"],
                "items": 0, "draft": 0, "in_review": 0,
                "published": 0, "unpublished": 0,
            }
    totals = body["content"]["totals"]
    assert totals["items"] == sum(
        c["items"] for c in body["content"]["collections"]
    )
    assert body["approvals"] == {
        "active": 0, "expiring_soon": 0, "expired": 0, "expiring": [],
    }
    assert body["media"] == {"total": 0, "public": 0, "private": 0}
    assert body["enquiries"] == {
        "new": 0, "in_progress": 0, "closed": 0, "awaiting_reply": 0, "latest": [],
    }
    assert body["staff"]["pending_invites"] == 0
    assert body["staff"]["expiring_invites"] == 0
    assert body["audit"] == {"last_entry_at": None, "latest": []}


async def test_dashboard_exact_counts_and_boundaries(api, db_session, keypair) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session, private_key, mfa_enrolled_at=datetime.now(UTC)
    )

    privacy_version_id = await publish_privacy(db_session)
    now = datetime.now(UTC)
    enquiry_specs = [
        ("New", None, now - timedelta(days=1)),
        ("New", now - timedelta(hours=2), now - timedelta(hours=3)),
        ("In progress", None, now - timedelta(hours=5)),
        ("In progress", now - timedelta(hours=6), now - timedelta(hours=7)),
        ("Closed", now - timedelta(hours=8), now - timedelta(days=2)),
        ("Closed", None, now - timedelta(days=3)),
    ]
    enquiry_ids = []
    for status, replied_at, created_at in enquiry_specs:
        enquiry_id, _ = await create_enquiry(
            db_session,
            privacy_version_id=privacy_version_id,
            name="Unique Visitor Name",
            email="unique-visitor@example.test",
            message="Unique private message",
            status=status,
            created_at=created_at,
            first_replied_at=replied_at,
        )
        enquiry_ids.append(enquiry_id)

    baseline = (await api.client.get(BASE, headers=headers)).json()

    await _faq(db_session, draft_state="draft")
    await _faq(db_session, draft_state="in_review", published=True)
    await _faq(db_session, draft_state="draft", published=True)
    await _faq(db_session, draft_state="in_review")
    await _faq(db_session, draft_state="draft", deleted=True)

    evidence_id = await _media(db_session, "private")
    await _media(db_session, "private")
    await _media(db_session, "public")
    await _media(db_session, "public")
    await _media(db_session, "public", deleted=True)

    today = london_today()
    expiring_today_project = await _project(db_session, "Expires today project")
    expiring_30_proof = await _proof(db_session, "Proof label thirty")
    far_project = await _project(db_session, "Far future project")
    expired_project = await _project(db_session, "Expired project")
    revoked_proof = await _proof(db_session, "Revoked proof")
    open_project = await _project(db_session, "Open ended project")
    future_project = await _project(db_session, "Future approved project")
    past = today - timedelta(days=60)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=today, project_version_id=expiring_today_project)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=today + timedelta(days=30),
                    proof_version_id=expiring_30_proof)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=today + timedelta(days=31),
                    project_version_id=far_project)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=today - timedelta(days=1),
                    project_version_id=expired_project)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=today + timedelta(days=5), revoked=True,
                    proof_version_id=revoked_proof)
    await _approval(db_session, evidence_id, approved_on=past,
                    expires_on=None, project_version_id=open_project)
    await _approval(db_session, evidence_id, approved_on=today + timedelta(days=1),
                    expires_on=today + timedelta(days=10),
                    project_version_id=future_project)

    await create_profile(db_session, role="Editor")
    await create_profile(db_session, role="Admin", disabled=True)
    await create_profile(db_session, role="Editor", disabled=True)
    invite_now = datetime.now(UTC)
    await create_invite(
        db_session, email="soon@example.test",
        expires_at=invite_now + timedelta(hours=24),
        created_at=invite_now - timedelta(days=6),
    )
    await create_invite(
        db_session, email="edge@example.test",
        expires_at=invite_now + timedelta(hours=48),
        created_at=invite_now - timedelta(days=5),
    )
    await create_invite(
        db_session, email="later@example.test",
        expires_at=invite_now + timedelta(hours=72),
        created_at=invite_now - timedelta(days=4),
    )
    await create_invite(
        db_session, email="accepted@example.test",
        expires_at=invite_now + timedelta(hours=12),
        created_at=invite_now - timedelta(days=6),
        accepted_at=invite_now,
    )
    await create_invite(
        db_session, email="revoked@example.test",
        expires_at=invite_now + timedelta(hours=12),
        created_at=invite_now - timedelta(days=6),
        revoked_at=invite_now,
    )
    await create_invite(
        db_session, email="lapsed@example.test",
        expires_at=invite_now - timedelta(hours=1),
        created_at=invite_now - timedelta(days=7, hours=1),
    )

    recent = now - timedelta(days=1)
    older_recent = now - timedelta(days=2)
    recent_id = await create_audit_entry(
        db_session, action="content.publish", entity_type="faq",
        summary="Audit summary marker", changes={"note_body": "audit secret"},
        ip_address="203.0.113.9", user_agent="dashboard-agent",
        created_at=recent,
    )
    older_id = await create_audit_entry(
        db_session, action="enquiry.status", entity_type="enquiry",
        created_at=older_recent,
    )
    old_id = await create_audit_entry(
        db_session, action="content.publish", entity_type="faq",
        created_at=now - timedelta(days=400),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Robots-Tag"] == "noindex"
    assert response.headers["X-Request-ID"]
    body = response.json()

    faqs = next(
        c for c in body["content"]["collections"] if c["collection"] == "faqs"
    )
    assert faqs == {
        "collection": "faqs", "items": 4, "draft": 2, "in_review": 2,
        "published": 2, "unpublished": 2,
    }
    # Totals also gain the five draft projects and two draft proof items
    # created as approval subjects (all unpublished).
    base_totals = baseline["content"]["totals"]
    assert body["content"]["totals"] == {
        "items": base_totals["items"] + 11,
        "draft": base_totals["draft"] + 9,
        "in_review": base_totals["in_review"] + 2,
        "published": base_totals["published"] + 2,
        "unpublished": base_totals["unpublished"] + 9,
    }

    assert body["approvals"]["active"] == baseline["approvals"]["active"] + 4
    assert body["approvals"]["expiring_soon"] == (
        baseline["approvals"]["expiring_soon"] + 2
    )
    assert body["approvals"]["expired"] == baseline["approvals"]["expired"] + 1
    expiring = body["approvals"]["expiring"]
    assert [(item["kind"], item["title"]) for item in expiring] == [
        ("project", "Expires today project"),
        ("proof_item", "Proof label thirty"),
    ]
    assert expiring[0]["expires_on"] == today.isoformat()
    assert expiring[1]["expires_on"] == (today + timedelta(days=30)).isoformat()

    assert body["media"] == {
        "total": baseline["media"]["total"] + 4,
        "public": baseline["media"]["public"] + 2,
        "private": baseline["media"]["private"] + 2,
    }

    # Enquiries were created before the baseline snapshot, so these are absolute.
    assert body["enquiries"]["new"] == 2
    assert body["enquiries"]["in_progress"] == 2
    assert body["enquiries"]["closed"] == 2
    assert body["enquiries"]["awaiting_reply"] == 2
    assert [item["id"] for item in body["enquiries"]["latest"]] == [
        str(enquiry_ids[index]) for index in (1, 2, 3, 0, 4)
    ]
    assert set(body["enquiries"]["latest"][0]) == {
        "id", "status", "created_at", "first_replied_at",
    }

    assert body["staff"]["active"] == baseline["staff"]["active"] + 1
    assert body["staff"]["admins"] == baseline["staff"]["admins"]
    assert body["staff"]["editors"] == baseline["staff"]["editors"] + 1
    assert body["staff"]["pending_invites"] == (
        baseline["staff"]["pending_invites"] + 3
    )
    assert body["staff"]["expiring_invites"] == (
        baseline["staff"]["expiring_invites"] + 2
    )

    assert [item["id"] for item in body["audit"]["latest"]] == [
        str(recent_id), str(older_id),
    ]
    assert datetime.fromisoformat(
        body["audit"]["last_entry_at"].replace("Z", "+00:00")
    ) == recent
    assert set(body["audit"]["latest"][0]) == {
        "id", "action", "entity_type", "created_at",
    }
    assert body["audit"]["latest"][0]["action"] == "content.publish"
    assert body["audit"]["latest"][0]["entity_type"] == "faq"

    assert str(old_id) not in response.text
    assert "Unique Visitor Name" not in response.text
    assert "unique-visitor@example.test" not in response.text
    assert "Unique private message" not in response.text
    assert "Internal note" not in response.text
    assert "Audit summary marker" not in response.text
    assert "audit secret" not in response.text
    assert "203.0.113.9" not in response.text
    assert "dashboard-agent" not in response.text
