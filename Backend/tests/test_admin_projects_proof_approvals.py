"""P5.1, P5.2 and P5.4: projects, proof items, approvals and category dependency.

The suite runs against the local Docker PostgreSQL through the shared
transactional fixtures. Tokens are minted locally, Storage is the fake adapter
and the Next.js revalidation hook stays unconfigured. Audit assertions check
that client contact names, evidence object keys and editorial copy never reach
an audit row.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.auth_helpers import create_profile, mint_token

PROJECTS = "/api/v1/admin/content/projects"
PROOF_ITEMS = "/api/v1/admin/content/proof-items"
CATEGORIES = "/api/v1/admin/content/service-categories"
APPROVALS = "/api/v1/admin/approvals"
MEDIA = "/api/v1/admin/media"
UPLOADS = f"{MEDIA}/uploads"
PREVIEW = "/api/v1/admin/preview"
PUBLIC_LANDING = "/api/v1/public/landing"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def staff_headers(
    db_session,
    private_key,
    *,
    role: str = "Admin",
    aal: str = "aal2",
    name: str | None = None,
) -> tuple[UUID, dict[str, str]]:
    user_id = await create_profile(
        db_session,
        role=role,
        name=name or f"{role} user",
        last_seen_at=datetime.now(UTC),
    )
    return user_id, bearer(mint_token(private_key, sub=user_id, aal=aal))


async def upload_media(
    api,
    headers: dict[str, str],
    *,
    visibility: str = "public",
    mime_type: str = "image/jpeg",
    filename: str = "image.jpg",
    byte_size: int = 1024,
    alt_text: str | None = "A project image",
) -> str:
    payload: dict[str, Any] = {
        "filename": filename,
        "mime_type": mime_type,
        "byte_size": byte_size,
        "visibility": visibility,
    }
    if alt_text is not None:
        payload["alt_text"] = alt_text
    presigned = await api.client.post(UPLOADS, json=payload, headers=headers)
    assert presigned.status_code == 201, presigned.text
    upload = presigned.json()
    completed = await api.client.post(
        MEDIA,
        json={
            "bucket": upload["bucket"],
            "object_key": upload["object_key"],
            "original_filename": filename,
            "mime_type": mime_type,
            "byte_size": byte_size,
            "checksum": "sha256:test",
            "width": 1200,
            "height": 800,
            "alt_text": alt_text,
            "visibility": visibility,
        },
        headers=headers,
    )
    assert completed.status_code == 201, completed.text
    return completed.json()["id"]


async def create_category(api, headers: dict[str, str], *, slug: str) -> dict[str, Any]:
    response = await api.client.post(
        CATEGORIES,
        json={
            "slug": slug,
            "data": {
                "collection": "service-categories",
                "name": f"Category {slug}",
            },
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def publish(api, headers: dict[str, str], path: str, item_id: str):
    return await api.client.post(f"{path}/{item_id}/publish", headers=headers)


def project_data(
    *,
    title: str = "Alpha project",
    category_id: UUID | str | None = None,
    media: list[dict[str, Any]] | None = None,
    result: str | None = "A real result",
) -> dict[str, Any]:
    return {
        "collection": "projects",
        "title": title,
        "client_need": "A conversion-focused site.",
        "work_done": "Design and build.",
        "result": result,
        "technologies": ["Python", "PostgreSQL"],
        "service_category_id": str(category_id) if category_id else None,
        "media": media or [],
    }


async def create_project(
    api,
    headers: dict[str, str],
    *,
    slug: str = "alpha-project",
    title: str = "Alpha project",
    category_id: UUID | str | None = None,
    media: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    response = await api.client.post(
        PROJECTS,
        json={
            "slug": slug,
            "data": project_data(
                title=title, category_id=category_id, media=media
            ),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def proof_data(
    *,
    kind: str = "figure",
    media_id: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    payloads: dict[str, dict[str, Any]] = {
        "figure": {
            "kind": "figure",
            "value": "24",
            "label": "Projects delivered",
        },
        "testimonial": {
            "kind": "testimonial",
            "quote": "They shipped on time.",
            "attribution_name": "Alex Example",
        },
        "logo": {
            "kind": "logo",
            "organisation_name": "Acme",
            "website_url": "https://acme.example",
        },
    }
    payload = {**payloads[kind], **overrides}
    return {
        "collection": "proof-items",
        "media_id": media_id,
        "payload": payload,
    }


async def create_proof_item(
    api,
    headers: dict[str, str],
    *,
    kind: str = "figure",
    media_id: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    response = await api.client.post(
        PROOF_ITEMS,
        json={"kind": kind, "data": proof_data(kind=kind, media_id=media_id, **overrides)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def save_draft(
    api,
    path: str,
    item_id: str,
    headers: dict[str, str],
    data: dict[str, Any],
    *,
    expected_version_id: str | None = None,
):
    body: dict[str, Any] = {"data": data}
    if expected_version_id is not None:
        body["expected_version_id"] = expected_version_id
    return await api.client.put(
        f"{path}/{item_id}/draft", json=body, headers=headers
    )


async def read_detail(api, path: str, item_id: str, headers: dict[str, str]) -> dict[str, Any]:
    response = await api.client.get(f"{path}/{item_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def landing(api) -> dict[str, Any]:
    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# P5.1 projects: versioned identity, media and preview
# ---------------------------------------------------------------------------


async def test_editor_creates_a_project_with_ordered_media_and_immutable_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    category = await create_category(api, headers, slug="web")
    cover_id = await upload_media(api, headers, alt_text="Project cover")
    screenshot_id = await upload_media(api, headers, alt_text="Screenshot")

    project = await create_project(
        api,
        headers,
        category_id=category["id"],
        media=[
            {"media_id": screenshot_id, "role": "screenshot", "sort_order": 1},
            {"media_id": cover_id, "role": "cover", "sort_order": 0},
        ],
    )

    assert project["collection"] == "projects"
    assert project["slug"] == "alpha-project"
    assert project["draft"]["data"]["collection"] == "projects"
    assert project["draft"]["data"]["media"] == [
        {"media_id": cover_id, "role": "cover", "sort_order": 0},
        {"media_id": screenshot_id, "role": "screenshot", "sort_order": 1},
    ]
    first_version_id = project["draft"]["id"]

    listed = await api.client.get(
        PROJECTS, params={"category_id": category["id"]}, headers=headers
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [project["id"]]

    found = await api.client.get(PROJECTS, params={"q": "alpha"}, headers=headers)
    assert [item["id"] for item in found.json()["items"]] == [project["id"]]

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(
            title="Edited project",
            category_id=category["id"],
            media=[
                {"media_id": cover_id, "role": "cover", "sort_order": 0},
            ],
        ),
        expected_version_id=first_version_id,
    )
    assert edited.status_code == 200, edited.text
    second_version_id = edited.json()["id"]
    assert second_version_id != first_version_id

    original = await api.client.get(
        f"{PROJECTS}/{project['id']}/versions/{first_version_id}",
        headers=headers,
    )
    assert original.status_code == 200
    assert original.json()["data"]["title"] == "Alpha project"
    assert len(original.json()["data"]["media"]) == 2

    stale = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Stale edit"),
        expected_version_id=first_version_id,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE project_versions SET title = 'Changed' WHERE id = :id"),
                {"id": first_version_id},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE project_media SET sort_order = 9 "
                    "WHERE project_version_id = :id"
                ),
                {"id": first_version_id},
            )

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["draft"]["id"] == second_version_id
    assert detail["published"] is None


async def test_project_preview_is_staff_only_and_marks_the_draft(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    project = await create_project(
        api, admin_headers, title="PREVIEW-PROJECT-MARKER"
    )

    preview = await api.client.get(
        f"{PREVIEW}/projects/{project['id']}", headers=editor_headers
    )
    assert preview.status_code == 200, preview.text
    assert preview.headers["cache-control"] == "no-store"
    assert preview.headers["x-robots-tag"] == "noindex"
    assert preview.json()["draft"]["data"]["title"] == "PREVIEW-PROJECT-MARKER"

    anonymous = await api.client.get(f"{PREVIEW}/projects/{project['id']}")
    assert anonymous.status_code == 401

    public = await landing(api)
    assert "PREVIEW-PROJECT-MARKER" not in str(public)


async def test_project_media_must_be_live_public_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    private_id = await upload_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="evidence.pdf",
        alt_text=None,
    )
    public_id = await upload_media(api, headers)
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": public_id},
    )

    private_media = await api.client.post(
        PROJECTS,
        json={
            "slug": "private-media",
            "data": project_data(
                media=[
                    {"media_id": private_id, "role": "cover", "sort_order": 0}
                ]
            ),
        },
        headers=headers,
    )
    assert private_media.status_code == 422
    assert "data.media" in private_media.json()["error"]["fields"]

    deleted_media = await api.client.post(
        PROJECTS,
        json={
            "slug": "deleted-media",
            "data": project_data(
                media=[
                    {"media_id": public_id, "role": "cover", "sort_order": 0}
                ]
            ),
        },
        headers=headers,
    )
    assert deleted_media.status_code == 422
    assert "data.media" in deleted_media.json()["error"]["fields"]


# ---------------------------------------------------------------------------
# P5.2 proof items: kinds, typed JSONB and preview
# ---------------------------------------------------------------------------


async def test_proof_items_are_created_by_kind_with_validated_jsonb(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    logo_media = await upload_media(api, headers, alt_text="Acme logo")

    figure = await create_proof_item(api, headers, kind="figure")
    testimonial = await create_proof_item(
        api, headers, kind="testimonial", quote="A real quote."
    )
    logo = await create_proof_item(
        api, headers, kind="logo", media_id=logo_media
    )

    assert figure["kind"] == "figure"
    assert figure["draft"]["data"]["payload"]["kind"] == "figure"
    assert testimonial["kind"] == "testimonial"
    assert logo["draft"]["data"]["media_id"] == logo_media

    filtered = await api.client.get(
        PROOF_ITEMS, params={"kind": "logo"}, headers=headers
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [logo["id"]]

    mismatched = await api.client.post(
        PROOF_ITEMS,
        json={
            "kind": "figure",
            "data": proof_data(kind="testimonial"),
        },
        headers=headers,
    )
    assert mismatched.status_code == 422
    assert mismatched.json()["error"]["code"] == "validation_error"

    changed_kind = await save_draft(
        api,
        PROOF_ITEMS,
        figure["id"],
        headers,
        proof_data(kind="testimonial"),
        expected_version_id=figure["draft"]["id"],
    )
    assert changed_kind.status_code == 422
    assert "data.payload.kind" in changed_kind.json()["error"]["fields"]

    with pytest.raises(DBAPIError, match="kind is immutable"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE proof_items SET kind = 'logo' WHERE id = :id"),
                {"id": figure["id"]},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE proof_item_versions SET payload = '{}'::jsonb "
                    "WHERE id = :id"
                ),
                {"id": figure["draft"]["id"]},
            )


async def test_proof_item_preview_and_versions_show_the_draft_to_staff(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key, role="Editor")
    item = await create_proof_item(
        api, headers, kind="testimonial", quote="FIRST-DRAFT-QUOTE"
    )

    edited = await save_draft(
        api,
        PROOF_ITEMS,
        item["id"],
        headers,
        proof_data(kind="testimonial", quote="SECOND-DRAFT-QUOTE"),
        expected_version_id=item["draft"]["id"],
    )
    assert edited.status_code == 200, edited.text

    preview = await api.client.get(
        f"{PREVIEW}/proof-items/{item['id']}", headers=headers
    )
    assert preview.status_code == 200
    assert preview.json()["draft"]["data"]["payload"]["quote"] == (
        "SECOND-DRAFT-QUOTE"
    )

    versions = await api.client.get(
        f"{PROOF_ITEMS}/{item['id']}/versions", headers=headers
    )
    assert versions.status_code == 200
    assert len(versions.json()["items"]) == 2

    stale = await save_draft(
        api,
        PROOF_ITEMS,
        item["id"],
        headers,
        proof_data(kind="testimonial", quote="STALE-QUOTE"),
        expected_version_id=item["draft"]["id"],
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    public = await landing(api)
    assert "SECOND-DRAFT-QUOTE" not in str(public)


# ---------------------------------------------------------------------------
# Approvals, publish gates and public visibility
# ---------------------------------------------------------------------------


def london_date() -> date:
    return datetime.now(UTC).astimezone(ZoneInfo("Europe/London")).date()


async def private_evidence(api, headers: dict[str, str]) -> str:
    return await upload_media(
        api,
        headers,
        visibility="private",
        mime_type="application/pdf",
        filename="permission.pdf",
        alt_text=None,
    )


async def record_approval(
    api,
    headers: dict[str, str],
    *,
    evidence_id: str,
    project_version_id: str | None = None,
    proof_item_version_id: str | None = None,
    approved_on: date | None = None,
    expires_on: date | None = None,
    approved_by: str = "CLIENT-CONTACT-NAME",
):
    return await api.client.post(
        APPROVALS,
        json={
            "project_version_id": project_version_id,
            "proof_item_version_id": proof_item_version_id,
            "approved_by": approved_by,
            "approved_on": (approved_on or london_date()).isoformat(),
            "expires_on": expires_on.isoformat() if expires_on else None,
            "evidence_media_id": evidence_id,
        },
        headers=headers,
    )


async def approval_audit(db_session) -> list[dict[str, Any]]:
    rows = (
        await db_session.execute(
            text(
                "SELECT action, entity_type, entity_id, summary, "
                "changes::text AS changes FROM audit_log "
                "WHERE action LIKE 'approval.%' ORDER BY created_at, id"
            )
        )
    ).all()
    return [row._asdict() for row in rows]


async def test_project_publish_requires_the_exact_version_approval(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    category = await create_category(api, headers, slug="approved-project")
    await publish(api, headers, CATEGORIES, category["id"])
    cover_id = await upload_media(api, headers, alt_text="Approved cover")
    evidence_id = await private_evidence(api, headers)

    project = await create_project(
        api,
        headers,
        category_id=category["id"],
        media=[{"media_id": cover_id, "role": "cover", "sort_order": 0}],
    )
    version_one = project["draft"]["id"]

    blocked = await publish(api, headers, PROJECTS, project["id"])
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    recorded = await record_approval(
        api,
        headers,
        project_version_id=version_one,
        evidence_id=evidence_id,
    )
    assert recorded.status_code == 201, recorded.text
    approval = recorded.json()
    assert approval["project_version_id"] == version_one
    assert approval["proof_item_version_id"] is None
    assert approval["approved_by"] == "CLIENT-CONTACT-NAME"
    assert approval["active"] is True
    assert approval["evidence_media_id"] == evidence_id
    assert "evidence_url" not in approval

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["approval"]["id"] == approval["id"]
    assert detail["approval"]["active"] is True

    published = await publish(api, headers, PROJECTS, project["id"])
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == version_one

    body = await landing(api)
    assert [item["title"] for item in body["featured_projects"]] == [
        "Alpha project"
    ]
    assert body["featured_projects"][0]["media"][0]["media"]["id"] == cover_id

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Second version", category_id=category["id"]),
        expected_version_id=version_one,
    )
    assert edited.status_code == 200, edited.text
    version_two = edited.json()["id"]

    stale_approval = await publish(api, headers, PROJECTS, project["id"])
    assert stale_approval.status_code == 409
    assert stale_approval.json()["error"]["code"] == "approval_required"

    replacement = await record_approval(
        api,
        headers,
        project_version_id=version_two,
        evidence_id=evidence_id,
        expires_on=london_date() + timedelta(days=365),
    )
    assert replacement.status_code == 201, replacement.text
    published_two = await publish(api, headers, PROJECTS, project["id"])
    assert published_two.status_code == 200, published_two.text
    assert [item["title"] for item in (await landing(api))["featured_projects"]] == [
        "Second version"
    ]

    active = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_two, "status": "active"},
        headers=headers,
    )
    assert active.status_code == 200
    assert [item["id"] for item in active.json()["items"]] == [
        replacement.json()["id"]
    ]

    first_revoke = await api.client.post(
        f"{APPROVALS}/{replacement.json()['id']}/revoke", headers=headers
    )
    assert first_revoke.status_code == 200, first_revoke.text
    assert first_revoke.json()["active"] is False
    assert first_revoke.json()["revoked_at"] is not None

    assert (await landing(api))["featured_projects"] == []

    again = await api.client.post(
        f"{APPROVALS}/{replacement.json()['id']}/revoke", headers=headers
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_state"

    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["approval"]["active"] is False

    audit = await approval_audit(db_session)
    assert {row["action"] for row in audit} == {
        "approval.record",
        "approval.revoke",
    }
    serialised = " ".join(
        f"{row['summary']} {row['changes']}" for row in audit
    )
    assert "CLIENT-CONTACT-NAME" not in serialised
    assert "permission.pdf" not in serialised
    assert "storage/v1" not in serialised


async def test_expired_or_revoked_approval_hides_published_content(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)

    project = await create_project(api, headers, title="EXPIRING-PROJECT")
    version_id = project["draft"]["id"]
    await record_approval(
        api,
        headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=2),
        expires_on=london_date() + timedelta(days=10),
    )
    assert (await publish(api, headers, PROJECTS, project["id"])).status_code == 200
    assert [item["title"] for item in (await landing(api))["featured_projects"]] == [
        "EXPIRING-PROJECT"
    ]

    await db_session.execute(
        text(
            "UPDATE approvals SET expires_on = CURRENT_DATE - 1 "
            "WHERE project_version_id = :version"
        ),
        {"version": version_id},
    )
    assert (await landing(api))["featured_projects"] == []

    edited = await save_draft(
        api,
        PROJECTS,
        project["id"],
        headers,
        project_data(title="Expired approval version"),
        expected_version_id=version_id,
    )
    assert edited.status_code == 200
    no_approval = await publish(api, headers, PROJECTS, project["id"])
    assert no_approval.status_code == 409
    assert no_approval.json()["error"]["code"] == "approval_required"

    expired_approval = await record_approval(
        api,
        headers,
        project_version_id=edited.json()["id"],
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=3),
        expires_on=london_date() - timedelta(days=1),
    )
    assert expired_approval.status_code == 201
    expired = await publish(api, headers, PROJECTS, project["id"])
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "approval_expired"
    expired_rows = await api.client.get(
        APPROVALS,
        params={
            "project_version_id": edited.json()["id"],
            "status": "expired",
        },
        headers=headers,
    )
    assert [row["id"] for row in expired_rows.json()["items"]] == [
        expired_approval.json()["id"]
    ]
    assert expired_rows.json()["items"][0]["active"] is False

    proof = await create_proof_item(
        api, headers, kind="figure", label="EXPIRING-FIGURE"
    )
    proof_version = proof["draft"]["id"]
    await record_approval(
        api,
        headers,
        proof_item_version_id=proof_version,
        evidence_id=evidence_id,
        approved_on=london_date() - timedelta(days=2),
        expires_on=london_date() + timedelta(days=10),
    )
    assert (
        await publish(api, headers, PROOF_ITEMS, proof["id"])
    ).status_code == 200
    assert [item["label"] for item in (await landing(api))["proof_figures"]] == [
        "EXPIRING-FIGURE"
    ]
    await db_session.execute(
        text(
            "UPDATE approvals SET expires_on = CURRENT_DATE - 1 "
            "WHERE proof_item_version_id = :version"
        ),
        {"version": proof_version},
    )
    assert (await landing(api))["proof_figures"] == []

    future = await create_project(api, headers, slug="future", title="FUTURE-PROJECT")
    await record_approval(
        api,
        headers,
        project_version_id=future["draft"]["id"],
        evidence_id=evidence_id,
        approved_on=london_date() + timedelta(days=2),
    )
    not_yet = await publish(api, headers, PROJECTS, future["id"])
    assert not_yet.status_code == 409
    assert not_yet.json()["error"]["code"] == "approval_required"


async def test_approval_contract_validation_and_role_guards(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, admin_headers = await staff_headers(db_session, private_key)
    _, editor_headers = await staff_headers(
        db_session, private_key, role="Editor"
    )
    _, aal1_headers = await staff_headers(
        db_session, private_key, aal="aal1"
    )
    project = await create_project(api, admin_headers)
    version_id = project["draft"]["id"]
    evidence_id = await private_evidence(api, admin_headers)
    public_id = await upload_media(api, admin_headers)
    deleted_private = await private_evidence(api, admin_headers)
    await db_session.execute(
        text("UPDATE media SET deleted_at = now() WHERE id = :id"),
        {"id": deleted_private},
    )

    assert (
        await api.client.get(APPROVALS, headers=editor_headers)
    ).status_code == 200
    editor_post = await record_approval(
        api,
        editor_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert editor_post.status_code == 403
    assert editor_post.json()["error"]["code"] == "forbidden"

    missing_mfa = await record_approval(
        api,
        aal1_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert missing_mfa.status_code == 403
    assert missing_mfa.json()["error"]["code"] == "mfa_required"
    assert (
        await api.client.get(APPROVALS, headers=aal1_headers)
    ).json()["error"]["code"] == "mfa_required"
    assert (
        await api.client.get(APPROVALS)
    ).status_code == 401

    neither = await api.client.post(
        APPROVALS,
        json={
            "approved_by": "Client",
            "approved_on": london_date().isoformat(),
            "evidence_media_id": evidence_id,
        },
        headers=admin_headers,
    )
    assert neither.status_code == 422

    both = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        proof_item_version_id=str(UUID(int=1)),
        evidence_id=evidence_id,
    )
    assert both.status_code == 422

    reversed_dates = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        approved_on=london_date(),
        expires_on=london_date() - timedelta(days=1),
    )
    assert reversed_dates.status_code == 422

    public_evidence = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=public_id,
    )
    assert public_evidence.status_code == 422
    assert "evidence_media_id" in public_evidence.json()["error"]["fields"]

    deleted_evidence = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=deleted_private,
    )
    assert deleted_evidence.status_code == 422
    assert "evidence_media_id" in deleted_evidence.json()["error"]["fields"]

    unknown_version = await record_approval(
        api,
        admin_headers,
        project_version_id=str(UUID(int=2)),
        evidence_id=evidence_id,
    )
    assert unknown_version.status_code == 404
    assert unknown_version.json()["error"]["code"] == "not_found"

    no_expiry = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
    )
    assert no_expiry.status_code == 201
    assert no_expiry.json()["expires_on"] is None
    assert no_expiry.json()["active"] is True

    superseded = await record_approval(
        api,
        admin_headers,
        project_version_id=version_id,
        evidence_id=evidence_id,
        expires_on=london_date() + timedelta(days=30),
    )
    assert superseded.status_code == 201, superseded.text
    assert superseded.json()["id"] != no_expiry.json()["id"]
    active_rows = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_id, "status": "active"},
        headers=admin_headers,
    )
    assert [row["id"] for row in active_rows.json()["items"]] == [
        superseded.json()["id"]
    ]
    revoked_rows = await api.client.get(
        APPROVALS,
        params={"project_version_id": version_id, "status": "revoked"},
        headers=admin_headers,
    )
    assert [row["id"] for row in revoked_rows.json()["items"]] == [
        no_expiry.json()["id"]
    ]
    assert revoked_rows.json()["items"][0]["revoked_at"] is not None

    editor_publish = await publish(api, editor_headers, PROJECTS, project["id"])
    assert editor_publish.status_code == 403
    aal1_publish = await publish(api, aal1_headers, PROJECTS, project["id"])
    assert aal1_publish.status_code == 403
    assert aal1_publish.json()["error"]["code"] == "mfa_required"


async def test_proof_approval_keeps_evidence_private_and_gates_publishing(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    logo_id = await upload_media(api, headers, alt_text="Client logo")
    evidence_id = await private_evidence(api, headers)
    item = await create_proof_item(
        api, headers, kind="logo", media_id=logo_id
    )

    blocked = await publish(api, headers, PROOF_ITEMS, item["id"])
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    recorded = await record_approval(
        api,
        headers,
        proof_item_version_id=item["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert recorded.status_code == 201, recorded.text
    published = await publish(api, headers, PROOF_ITEMS, item["id"])
    assert published.status_code == 200, published.text

    response = await api.client.get(PUBLIC_LANDING)
    assert response.status_code == 200
    body = response.json()
    [logo] = body["client_logos"]
    assert logo["organisation_name"] == "Acme"
    assert logo["media"]["id"] == logo_id
    assert evidence_id not in response.text
    assert "CLIENT-CONTACT-NAME" not in response.text
    assert "permission.pdf" not in response.text

    revoked = await api.client.post(
        f"{APPROVALS}/{recorded.json()['id']}/revoke", headers=headers
    )
    assert revoked.status_code == 200
    assert (await landing(api))["client_logos"] == []


async def test_public_landing_lists_only_approved_unexpired_projects(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)

    visible = await create_project(api, headers, slug="visible", title="VISIBLE")
    expired = await create_project(api, headers, slug="expired", title="EXPIRED")
    revoked = await create_project(api, headers, slug="revoked", title="REVOKED")
    await create_project(
        api, headers, slug="unapproved", title="UNAPPROVED"
    )

    for project, marker in ((visible, "VISIBLE"), (expired, "EXPIRED")):
        approval = await record_approval(
            api,
            headers,
            project_version_id=project["draft"]["id"],
            evidence_id=evidence_id,
            expires_on=london_date() + timedelta(days=10),
        )
        assert approval.status_code == 201
        assert (
            await publish(api, headers, PROJECTS, project["id"])
        ).status_code == 200

    revoked_approval = await record_approval(
        api,
        headers,
        project_version_id=revoked["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert revoked_approval.status_code == 201
    assert (
        await publish(api, headers, PROJECTS, revoked["id"])
    ).status_code == 200
    assert (
        await api.client.post(
            f"{APPROVALS}/{revoked_approval.json()['id']}/revoke",
            headers=headers,
        )
    ).status_code == 200

    await db_session.execute(
        text(
            "UPDATE approvals SET approved_on = CURRENT_DATE - 2, "
            "expires_on = CURRENT_DATE - 1 "
            "WHERE project_version_id = :version"
        ),
        {"version": expired["draft"]["id"]},
    )

    body = await landing(api)
    assert [item["title"] for item in body["featured_projects"]] == ["VISIBLE"]
    for marker in ("EXPIRED", "REVOKED", "UNAPPROVED"):
        assert marker not in str(body)


# ---------------------------------------------------------------------------
# P5.4 category dependency on the project side
# ---------------------------------------------------------------------------


async def test_project_with_unpublished_category_cannot_be_published(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    category = await create_category(api, headers, slug="unpublished-category")
    project = await create_project(
        api,
        headers,
        slug="blocked-project",
        title="Blocked project",
        category_id=category["id"],
    )
    approval = await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert approval.status_code == 201

    blocked = await publish(api, headers, PROJECTS, project["id"])

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "invalid_state"
    assert "category" in blocked.json()["error"]["message"].lower()
    detail = await read_detail(api, PROJECTS, project["id"], headers)
    assert detail["published_version_id"] is None

    assert (
        await publish(api, headers, CATEGORIES, category["id"])
    ).status_code == 200
    published = await publish(api, headers, PROJECTS, project["id"])
    assert published.status_code == 200, published.text
    assert published.json()["published_version_id"] == project["draft"]["id"]

    uncategorised = await create_project(
        api, headers, slug="uncategorised-project", title="Uncategorised"
    )
    assert (
        await record_approval(
            api,
            headers,
            project_version_id=uncategorised["draft"]["id"],
            evidence_id=evidence_id,
        )
    ).status_code == 201
    assert (
        await publish(api, headers, PROJECTS, uncategorised["id"])
    ).status_code == 200


async def test_category_dependency_counts_project_versions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    category = await create_category(api, headers, slug="project-category")
    await publish(api, headers, CATEGORIES, category["id"])

    project = await create_project(
        api, headers, category_id=category["id"], title="Dependent project"
    )

    delete_draft_reference = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert delete_draft_reference.status_code == 409
    assert (
        delete_draft_reference.json()["error"]["code"] == "category_in_use"
    )

    await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (
        await publish(api, headers, PROJECTS, project["id"])
    ).status_code == 200

    unpublish = await api.client.post(
        f"{CATEGORIES}/{category['id']}/unpublish", headers=headers
    )
    assert unpublish.status_code == 409
    assert unpublish.json()["error"]["code"] == "category_in_use"
    delete_published_reference = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert delete_published_reference.status_code == 409

    with pytest.raises(DBAPIError, match="cannot be unpublished"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "UPDATE service_categories SET published_version_id = NULL "
                    "WHERE id = :id"
                ),
                {"id": category["id"]},
            )

    with pytest.raises(DBAPIError, match="cannot be deleted"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE service_categories SET deleted_at = now() WHERE id = :id"),
                {"id": category["id"]},
            )

    assert (
        await api.client.post(
            f"{PROJECTS}/{project['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(
            f"{PROJECTS}/{project['id']}", headers=headers
        )
    ).status_code == 204
    retained_version = await api.client.delete(
        f"{CATEGORIES}/{category['id']}", headers=headers
    )
    assert retained_version.status_code == 409
    assert retained_version.json()["error"]["code"] == "category_in_use"

    free = await create_category(api, headers, slug="free-project-category")
    await publish(api, headers, CATEGORIES, free["id"])
    assert (
        await api.client.post(
            f"{CATEGORIES}/{free['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(f"{CATEGORIES}/{free['id']}", headers=headers)
    ).status_code == 204


# ---------------------------------------------------------------------------
# Order and rollback
# ---------------------------------------------------------------------------


async def test_project_order_and_rollback_restore_versions_and_media(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    first_cover = await upload_media(api, headers, alt_text="First cover")
    second_cover = await upload_media(api, headers, alt_text="Second cover")

    first = await create_project(
        api,
        headers,
        slug="first-project",
        title="FIRST-PROJECT",
        media=[{"media_id": first_cover, "role": "cover", "sort_order": 0}],
    )
    second = await create_project(
        api,
        headers,
        slug="second-project",
        title="SECOND-PROJECT",
        media=[{"media_id": second_cover, "role": "cover", "sort_order": 0}],
    )
    for project in (first, second):
        approval = await record_approval(
            api,
            headers,
            project_version_id=project["draft"]["id"],
            evidence_id=evidence_id,
        )
        assert approval.status_code == 201
        assert (
            await publish(api, headers, PROJECTS, project["id"])
        ).status_code == 200

    order = await api.client.post(
        f"{PROJECTS}/order",
        json={
            "items": [
                {"id": second["id"], "position": 1},
                {"id": first["id"], "position": 2},
            ]
        },
        headers=headers,
    )
    assert order.status_code == 200, order.text
    assert [item["id"] for item in order.json()["items"]] == [
        second["id"],
        first["id"],
    ]
    assert [
        item["title"] for item in (await landing(api))["featured_projects"]
    ] == ["SECOND-PROJECT", "FIRST-PROJECT"]

    edited = await save_draft(
        api,
        PROJECTS,
        first["id"],
        headers,
        project_data(
            title="FIRST-PROJECT-EDITED",
            media=[{"media_id": second_cover, "role": "cover", "sort_order": 0}],
        ),
        expected_version_id=first["draft"]["id"],
    )
    assert edited.status_code == 200, edited.text
    edited_version = edited.json()["id"]
    approval = await record_approval(
        api,
        headers,
        project_version_id=edited_version,
        evidence_id=evidence_id,
    )
    assert approval.status_code == 201
    assert (
        await publish(api, headers, PROJECTS, first["id"])
    ).status_code == 200
    live = await landing(api)
    assert [item["title"] for item in live["featured_projects"]] == [
        "SECOND-PROJECT",
        "FIRST-PROJECT-EDITED",
    ]
    assert live["featured_projects"][1]["media"][0]["media"]["id"] == second_cover

    original_approval = await api.client.get(
        APPROVALS,
        params={
            "project_version_id": first["draft"]["id"],
            "status": "active",
        },
        headers=headers,
    )
    # The first version still carries its own active approval from publishing.
    assert len(original_approval.json()["items"]) == 1
    assert (
        await api.client.post(
            f"{APPROVALS}/{original_approval.json()['items'][0]['id']}/revoke",
            headers=headers,
        )
    ).status_code == 200

    blocked = await api.client.post(
        f"{PROJECTS}/{first['id']}/rollback",
        json={"version_id": first["draft"]["id"]},
        headers=headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "approval_required"

    fresh = await record_approval(
        api,
        headers,
        project_version_id=first["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert fresh.status_code == 201, fresh.text
    rolled_back = await api.client.post(
        f"{PROJECTS}/{first['id']}/rollback",
        json={"version_id": first["draft"]["id"]},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert rolled_back.json()["published_version_id"] == first["draft"]["id"]
    live = await landing(api)
    assert [item["title"] for item in live["featured_projects"]] == [
        "SECOND-PROJECT",
        "FIRST-PROJECT",
    ]
    assert live["featured_projects"][1]["media"][0]["media"]["id"] == first_cover


async def test_proof_item_order_and_rollback_restore_the_published_pointer(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    logo_media = await upload_media(api, headers, alt_text="Client logo")

    figure_one = await create_proof_item(
        api, headers, kind="figure", label="FIRST-FIGURE"
    )
    figure_two = await create_proof_item(
        api, headers, kind="figure", label="SECOND-FIGURE"
    )
    for item in (figure_one, figure_two):
        assert (
            await record_approval(
                api,
                headers,
                proof_item_version_id=item["draft"]["id"],
                evidence_id=evidence_id,
            )
        ).status_code == 201
        assert (
            await publish(api, headers, PROOF_ITEMS, item["id"])
        ).status_code == 200

    order = await api.client.post(
        f"{PROOF_ITEMS}/order",
        json={
            "items": [
                {"id": figure_two["id"], "position": 1},
                {"id": figure_one["id"], "position": 2},
            ]
        },
        headers=headers,
    )
    assert order.status_code == 200, order.text
    assert [item["label"] for item in (await landing(api))["proof_figures"]] == [
        "SECOND-FIGURE",
        "FIRST-FIGURE",
    ]

    logo = await create_proof_item(
        api, headers, kind="logo", media_id=logo_media
    )
    first_version = logo["draft"]["id"]
    first_approval = await record_approval(
        api,
        headers,
        proof_item_version_id=first_version,
        evidence_id=evidence_id,
    )
    assert first_approval.status_code == 201
    assert (
        await publish(api, headers, PROOF_ITEMS, logo["id"])
    ).status_code == 200

    edited = await save_draft(
        api,
        PROOF_ITEMS,
        logo["id"],
        headers,
        proof_data(
            kind="logo",
            media_id=logo_media,
            organisation_name="BETA-ORGANISATION",
        ),
        expected_version_id=first_version,
    )
    assert edited.status_code == 200, edited.text
    second_version = edited.json()["id"]
    assert (
        await record_approval(
            api,
            headers,
            proof_item_version_id=second_version,
            evidence_id=evidence_id,
        )
    ).status_code == 201
    assert (
        await publish(api, headers, PROOF_ITEMS, logo["id"])
    ).status_code == 200
    [published_logo] = (await landing(api))["client_logos"]
    assert published_logo["organisation_name"] == "BETA-ORGANISATION"

    rolled_back = await api.client.post(
        f"{PROOF_ITEMS}/{logo['id']}/rollback",
        json={"version_id": first_version},
        headers=headers,
    )
    assert rolled_back.status_code == 200, rolled_back.text
    [published_logo] = (await landing(api))["client_logos"]
    assert published_logo["organisation_name"] == "Acme"


async def test_project_and_proof_soft_delete_hide_public_content(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(db_session, private_key)
    evidence_id = await private_evidence(api, headers)
    cover_id = await upload_media(api, headers, alt_text="Deleted cover")

    project = await create_project(
        api,
        headers,
        slug="deleted-project",
        title="DELETED-PROJECT",
        media=[{"media_id": cover_id, "role": "cover", "sort_order": 0}],
    )
    await record_approval(
        api,
        headers,
        project_version_id=project["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (await publish(api, headers, PROJECTS, project["id"])).status_code == 200
    unpublished = await api.client.post(
        f"{PROJECTS}/{project['id']}/unpublish", headers=headers
    )
    assert unpublished.status_code == 200, unpublished.text
    assert unpublished.json()["draft"]["data"]["media"] == [
        {"media_id": cover_id, "role": "cover", "sort_order": 0}
    ]
    deleted = await api.client.delete(
        f"{PROJECTS}/{project['id']}", headers=headers
    )
    assert deleted.status_code == 204

    proof = await create_proof_item(
        api, headers, kind="figure", label="DELETED-FIGURE"
    )
    await record_approval(
        api,
        headers,
        proof_item_version_id=proof["draft"]["id"],
        evidence_id=evidence_id,
    )
    assert (await publish(api, headers, PROOF_ITEMS, proof["id"])).status_code == 200
    assert (
        await api.client.post(
            f"{PROOF_ITEMS}/{proof['id']}/unpublish", headers=headers
        )
    ).status_code == 200
    assert (
        await api.client.delete(
            f"{PROOF_ITEMS}/{proof['id']}", headers=headers
        )
    ).status_code == 204

    body = await landing(api)
    assert body["featured_projects"] == []
    assert body["proof_figures"] == []
    assert "DELETED-PROJECT" not in str(body)
    assert "DELETED-FIGURE" not in str(body)

    missing = await api.client.get(
        f"{PROJECTS}/{project['id']}", headers=headers
    )
    assert missing.status_code == 404
