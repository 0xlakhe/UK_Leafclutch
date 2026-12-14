"""Dashboard summary contract tests."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import yaml
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.features.dashboard.service as dashboard_service
from app.core.time import months_before
from app.db.ids import uuid7
from app.features.dashboard.schemas import DashboardSummary
from tests.audit_helpers import create_audit_entry
from tests.auth_helpers import create_invite, create_profile, mint_token
from tests.enquiry_helpers import create_enquiry, create_note, publish_privacy
from tests.test_admin_users import bearer, staff_headers

BASE = "/api/v1/admin/dashboard"
SPEC_PATH = Path(__file__).parents[1] / "docs" / "openapi.yaml"
LONDON = ZoneInfo("Europe/London")
# 2026-07-01 23:30 UTC is 2026-07-02 00:30 BST in Europe/London.
LONDON_DIFFERENT_DAY = date(2026, 7, 2)
FROZEN_UTC = datetime(2026, 7, 1, 23, 30, tzinfo=UTC)


def _freeze_london_today(
    monkeypatch, day: date = LONDON_DIFFERENT_DAY
) -> date:
    assert FROZEN_UTC.date() != day
    assert FROZEN_UTC.astimezone(LONDON).date() == day
    monkeypatch.setattr(dashboard_service, "london_today", lambda: day)
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: FROZEN_UTC)
    return day


async def _hide_seed_content(session: AsyncSession) -> None:
    for table in (
        "page_sections",
        "services",
        "service_categories",
        "projects",
        "proof_items",
        "faqs",
        "legal_pages",
    ):
        await session.execute(
            text(
                f"UPDATE {table} SET deleted_at = now() "
                "WHERE deleted_at IS NULL"
            )
        )
    await session.flush()


async def _finish_identity(
    session: AsyncSession,
    table: str,
    identity_id: UUID,
    *,
    draft_version_id: UUID | None,
    published_version_id: UUID | None,
    draft_state: str,
    deleted: bool,
    updated_at: datetime | None,
    updated_by: UUID | None,
) -> None:
    await session.execute(
        text(
            f"UPDATE {table} SET draft_version_id = :draft, "
            "published_version_id = :published, draft_state = :state, "
            "deleted_at = :deleted, updated_at = :updated_at, "
            "updated_by_user_id = :updated_by WHERE id = :id"
        ),
        {
            "id": identity_id,
            "draft": draft_version_id,
            "published": published_version_id,
            "state": draft_state,
            "deleted": datetime.now(UTC) if deleted else None,
            "updated_at": updated_at or datetime.now(UTC),
            "updated_by": updated_by,
        },
    )
    await session.flush()


async def _category(
    session: AsyncSession,
    *,
    draft_name: str | None = "Category",
    published_name: str | None = None,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    category_id = item_id or uuid7()
    await session.execute(
        text("INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1
    if same_version:
        assert draft_name is not None
        version_id = uuid7()
        await session.execute(
            text(
                "INSERT INTO service_category_versions "
                "(id, service_category_id, version_number, name) "
                "VALUES (:id, :category, :number, :name)"
            ),
            {
                "id": version_id,
                "category": category_id,
                "number": version_number,
                "name": draft_name,
            },
        )
        draft_id = version_id
        published_id = version_id
    else:
        if published_name is not None:
            published_id = uuid7()
            await session.execute(
                text(
                    "INSERT INTO service_category_versions "
                    "(id, service_category_id, version_number, name) "
                    "VALUES (:id, :category, :number, :name)"
                ),
                {
                    "id": published_id,
                    "category": category_id,
                    "number": version_number,
                    "name": published_name,
                },
            )
            version_number += 1
        if draft_name is not None:
            draft_id = uuid7()
            await session.execute(
                text(
                    "INSERT INTO service_category_versions "
                    "(id, service_category_id, version_number, name) "
                    "VALUES (:id, :category, :number, :name)"
                ),
                {
                    "id": draft_id,
                    "category": category_id,
                    "number": version_number,
                    "name": draft_name,
                },
            )
    await _finish_identity(
        session,
        "service_categories",
        category_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return category_id, draft_id, published_id


async def _service(
    session: AsyncSession,
    *,
    category_id: UUID,
    draft_title: str | None = "Service",
    published_title: str | None = None,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    service_id = item_id or uuid7()
    await session.execute(
        text("INSERT INTO services (id, slug) VALUES (:id, :slug)"),
        {"id": service_id, "slug": f"service-{service_id.hex}"},
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1

    async def insert_version(version_id: UUID, title: str, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO service_versions "
                "(id, service_id, version_number, service_category_id, title, "
                "short_description) VALUES "
                "(:id, :service, :number, :category, :title, 'Short description')"
            ),
            {
                "id": version_id,
                "service": service_id,
                "number": number,
                "category": category_id,
                "title": title,
            },
        )

    if same_version:
        assert draft_title is not None
        version_id = uuid7()
        await insert_version(version_id, draft_title, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published_title is not None:
            published_id = uuid7()
            await insert_version(published_id, published_title, version_number)
            version_number += 1
        if draft_title is not None:
            draft_id = uuid7()
            await insert_version(draft_id, draft_title, version_number)
    await _finish_identity(
        session,
        "services",
        service_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return service_id, draft_id, published_id


async def _project(
    session: AsyncSession,
    *,
    draft_title: str | None = "Project",
    published_title: str | None = None,
    extra_version_title: str | None = None,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    project_id = item_id or uuid7()
    await session.execute(
        text("INSERT INTO projects (id, slug) VALUES (:id, :slug)"),
        {"id": project_id, "slug": f"project-{project_id.hex}"},
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1

    async def insert_version(version_id: UUID, title: str, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO project_versions "
                "(id, project_id, version_number, title, client_need, work_done) "
                "VALUES (:id, :project, :number, :title, 'Need', 'Work')"
            ),
            {
                "id": version_id,
                "project": project_id,
                "number": number,
                "title": title,
            },
        )

    if same_version:
        assert draft_title is not None
        version_id = uuid7()
        await insert_version(version_id, draft_title, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published_title is not None:
            published_id = uuid7()
            await insert_version(published_id, published_title, version_number)
            version_number += 1
        if draft_title is not None:
            draft_id = uuid7()
            await insert_version(draft_id, draft_title, version_number)
    if extra_version_title is not None:
        existing = max(
            int(same_version),
            1 if draft_id is not None else 0,
            1 if published_id is not None else 0,
        )
        await insert_version(uuid7(), extra_version_title, existing + 1)
    await _finish_identity(
        session,
        "projects",
        project_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return project_id, draft_id, published_id


async def _proof(
    session: AsyncSession,
    *,
    kind: str = "figure",
    draft_version: bool = True,
    published: bool = False,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    proof_id = item_id or uuid7()
    await session.execute(
        text("INSERT INTO proof_items (id, kind) VALUES (:id, :kind)"),
        {"id": proof_id, "kind": kind},
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1
    payload = json.dumps({"kind": kind})

    async def insert_version(version_id: UUID, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO proof_item_versions "
                "(id, proof_item_id, version_number, payload) "
                "VALUES (:id, :item, :number, CAST(:payload AS jsonb))"
            ),
            {
                "id": version_id,
                "item": proof_id,
                "number": number,
                "payload": payload,
            },
        )

    if same_version and (draft_version or published):
        version_id = uuid7()
        await insert_version(version_id, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published:
            published_id = uuid7()
            await insert_version(published_id, version_number)
            version_number += 1
        if draft_version:
            draft_id = uuid7()
            await insert_version(draft_id, version_number)
    await _finish_identity(
        session,
        "proof_items",
        proof_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return proof_id, draft_id, published_id


async def _faq(
    session: AsyncSession,
    *,
    draft_question: str | None = "Question?",
    published_question: str | None = None,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    faq_id = item_id or uuid7()
    await session.execute(
        text("INSERT INTO faqs (id) VALUES (:id)"), {"id": faq_id}
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1

    async def insert_version(version_id: UUID, question: str, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO faq_versions "
                "(id, faq_id, version_number, question, answer) "
                "VALUES (:id, :faq, :number, :question, 'Answer.')"
            ),
            {
                "id": version_id,
                "faq": faq_id,
                "number": number,
                "question": question,
            },
        )

    if same_version:
        assert draft_question is not None
        version_id = uuid7()
        await insert_version(version_id, draft_question, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published_question is not None:
            published_id = uuid7()
            await insert_version(published_id, published_question, version_number)
            version_number += 1
        if draft_question is not None:
            draft_id = uuid7()
            await insert_version(draft_id, draft_question, version_number)
    await _finish_identity(
        session,
        "faqs",
        faq_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return faq_id, draft_id, published_id


async def _page_section(
    session: AsyncSession,
    *,
    section_key: str = "hero",
    position: int = 1,
    draft_version: bool = True,
    published: bool = False,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    section_id = item_id or uuid7()
    await session.execute(
        text(
            "INSERT INTO page_sections "
            "(id, section_key, position) "
            "VALUES (:id, :key, :position)"
        ),
        {"id": section_id, "key": section_key, "position": position},
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1
    payload = json.dumps({"section_key": section_key})

    async def insert_version(version_id: UUID, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO page_section_versions "
                "(id, page_section_id, version_number, payload) "
                "VALUES (:id, :section, :number, CAST(:payload AS jsonb))"
            ),
            {
                "id": version_id,
                "section": section_id,
                "number": number,
                "payload": payload,
            },
        )

    if same_version and (draft_version or published):
        version_id = uuid7()
        await insert_version(version_id, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published:
            published_id = uuid7()
            await insert_version(published_id, version_number)
            version_number += 1
        if draft_version:
            draft_id = uuid7()
            await insert_version(draft_id, version_number)
    await _finish_identity(
        session,
        "page_sections",
        section_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return section_id, draft_id, published_id


async def _legal_page(
    session: AsyncSession,
    *,
    author_id: UUID,
    page_key: str = "terms",
    draft_title: str | None = "Terms",
    published_title: str | None = None,
    same_version: bool = False,
    draft_state: str = "draft",
    deleted: bool = False,
    updated_at: datetime | None = None,
    updated_by: UUID | None = None,
    item_id: UUID | None = None,
) -> tuple[UUID, UUID | None, UUID | None]:
    page_id = item_id or uuid7()
    await session.execute(
        text(
            "INSERT INTO legal_pages (id, page_key, slug) "
            "VALUES (:id, :key, :slug)"
        ),
        {
            "id": page_id,
            "key": page_key,
            "slug": f"{page_key}-{page_id.hex}",
        },
    )
    draft_id: UUID | None = None
    published_id: UUID | None = None
    version_number = 1

    async def insert_version(version_id: UUID, title: str, number: int) -> None:
        await session.execute(
            text(
                "INSERT INTO legal_page_versions "
                "(id, legal_page_id, version_number, title, body, effective_on, "
                "author_id) VALUES "
                "(:id, :page, :number, :title, 'Body', CURRENT_DATE, :author)"
            ),
            {
                "id": version_id,
                "page": page_id,
                "number": number,
                "title": title,
                "author": author_id,
            },
        )

    if same_version:
        assert draft_title is not None
        version_id = uuid7()
        await insert_version(version_id, draft_title, version_number)
        draft_id = version_id
        published_id = version_id
    else:
        if published_title is not None:
            published_id = uuid7()
            await insert_version(published_id, published_title, version_number)
            version_number += 1
        if draft_title is not None:
            draft_id = uuid7()
            await insert_version(draft_id, draft_title, version_number)
    await _finish_identity(
        session,
        "legal_pages",
        page_id,
        draft_version_id=draft_id,
        published_version_id=published_id,
        draft_state=draft_state,
        deleted=deleted,
        updated_at=updated_at,
        updated_by=updated_by,
    )
    return page_id, draft_id, published_id


async def _media(
    session: AsyncSession,
    visibility: str,
    *,
    deleted: bool = False,
    object_key: str | None = None,
    original_filename: str | None = None,
) -> UUID:
    media_id = uuid7()
    public = visibility == "public"
    await session.execute(
        text(
            "INSERT INTO media "
            "(id, bucket, object_key, original_filename, mime_type, byte_size, "
            "checksum, alt_text, visibility, deleted_at) VALUES "
            "(:id, :bucket, :key, :filename, :mime, 10, 'abc', :alt, :visibility, "
            ":deleted)"
        ),
        {
            "id": media_id,
            "bucket": "site-media" if public else "proof-evidence",
            "key": object_key or f"media/{media_id.hex}",
            "filename": original_filename
            or ("photo.png" if public else "evidence.pdf"),
            "mime": "image/png" if public else "application/pdf",
            "alt": "Alt text" if public else None,
            "visibility": visibility,
            "deleted": datetime.now(UTC) if deleted else None,
        },
    )
    await session.flush()
    return media_id


async def _approval(
    session: AsyncSession,
    *,
    evidence_id: UUID,
    approved_on: date,
    expires_on: date | None,
    project_version_id: UUID | None = None,
    proof_version_id: UUID | None = None,
    revoked: bool = False,
    approval_id: UUID | None = None,
) -> UUID:
    approval_id = approval_id or uuid7()
    await session.execute(
        text(
            "INSERT INTO approvals "
            "(id, project_version_id, proof_item_version_id, evidence_media_id, "
            "approved_by, approved_on, expires_on, revoked_at) VALUES "
            "(:id, :project, :proof, :evidence, 'Client contact', :approved, "
            ":expires, :revoked)"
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


async def test_dashboard_auth_and_headers(api, db_session, keypair) -> None:
    private_key, _ = keypair

    missing = await api.client.get(BASE)
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "invalid_token"

    invalid = await api.client.get(BASE, headers=bearer("not-a-token"))
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "invalid_token"

    outsider = await api.client.get(
        BASE, headers=bearer(mint_token(private_key, sub=uuid4()))
    )
    assert outsider.status_code == 403
    assert outsider.json()["error"]["code"] == "forbidden"

    _, aal1 = await staff_headers(db_session, private_key, aal="aal1")
    aal1_response = await api.client.get(BASE, headers=aal1)
    assert aal1_response.status_code == 403
    assert aal1_response.json()["error"]["code"] == "mfa_required"

    _, disabled = await staff_headers(db_session, private_key, disabled=True)
    disabled_response = await api.client.get(BASE, headers=disabled)
    assert disabled_response.status_code == 403
    assert disabled_response.json()["error"]["code"] == "forbidden"

    _, idle = await staff_headers(
        db_session,
        private_key,
        last_seen_at=datetime.now(UTC) - timedelta(hours=13),
    )
    idle_response = await api.client.get(BASE, headers=idle)
    assert idle_response.status_code == 401
    assert idle_response.json()["error"]["code"] == "session_idle"

    _, admin = await staff_headers(
        db_session,
        private_key,
        role="Admin",
        mfa_enrolled_at=datetime.now(UTC),
    )
    admin_response = await api.client.get(BASE, headers=admin)
    assert admin_response.status_code == 200
    assert admin_response.headers["Cache-Control"] == "no-store"
    assert admin_response.headers["X-Robots-Tag"] == "noindex"
    assert admin_response.headers["X-Request-ID"]

    _, editor = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    editor_response = await api.client.get(BASE, headers=editor)
    assert editor_response.status_code == 200
    assert editor_response.headers["Cache-Control"] == "no-store"
    assert editor_response.headers["X-Robots-Tag"] == "noindex"
    assert editor_response.headers["X-Request-ID"]


async def test_dashboard_window_days_default_custom_and_validation(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )

    default = await api.client.get(BASE, headers=headers)
    assert default.status_code == 200
    body = default.json()
    assert body["window_days"] == 30
    assert body["generated_at"].endswith("Z")
    generated = datetime.fromisoformat(
        body["generated_at"].replace("Z", "+00:00")
    )
    assert abs((datetime.now(UTC) - generated).total_seconds()) < 60

    for window in (1, 7, 365):
        response = await api.client.get(
            BASE, headers=headers, params={"window_days": window}
        )
        assert response.status_code == 200, window
        assert response.json()["window_days"] == window

    for invalid in ("0", "366"):
        response = await api.client.get(
            BASE, headers=headers, params={"window_days": invalid}
        )
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert "window_days" in error["fields"]


async def test_dashboard_role_scoping_and_editor_queries(
    api, db_session, keypair, monkeypatch
) -> None:
    private_key, _ = keypair
    editor_id, _ = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    editor_headers = bearer(
        mint_token(
            private_key,
            sub=editor_id,
            aal="aal2",
            extra={"role": "Admin", "user_metadata": {"role": "Admin"}},
        )
    )
    editor_headers_with_headers = {
        **editor_headers,
        "X-Role": "Admin",
        "X-Required-Role": "Admin",
    }
    await _hide_seed_content(db_session)
    base = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    draft_faq_id, _, _ = await _faq(
        db_session,
        draft_question="Editor draft FAQ",
        updated_at=base + timedelta(minutes=1),
        updated_by=editor_id,
    )
    _, _, _ = await _faq(
        db_session,
        draft_question="Editor published FAQ",
        same_version=True,
        updated_at=base + timedelta(minutes=2),
    )
    project_id, project_version_id, _ = await _project(
        db_session,
        draft_title="Editor project",
        updated_at=base + timedelta(minutes=3),
    )
    assert project_version_id is not None
    evidence_id = await _media(db_session, "private")
    await _media(db_session, "public")
    today = _freeze_london_today(monkeypatch)
    approval_id = await _approval(
        db_session,
        evidence_id=evidence_id,
        approved_on=today - timedelta(days=1),
        expires_on=today + timedelta(days=5),
        project_version_id=project_version_id,
    )

    statements: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()).lower())

    connection = db_session.bind.sync_connection
    event.listen(connection, "before_cursor_execute", capture)
    try:
        editor_response = await api.client.get(
            BASE,
            headers=editor_headers_with_headers,
            params={"window_days": 30, "role": "Admin"},
        )
    finally:
        event.remove(connection, "before_cursor_execute", capture)

    assert editor_response.status_code == 200
    editor_body = editor_response.json()
    assert set(editor_body) == {
        "generated_at",
        "window_days",
        "content",
        "approvals",
        "media",
        "enquiries",
        "staff",
        "activity",
        "recent_activity",
    }
    assert editor_body["enquiries"] is None
    assert editor_body["staff"] is None
    assert editor_body["activity"] is None
    assert editor_body["recent_activity"] is None
    assert editor_body["content"]["pipeline"] == {
        "draft": 2,
        "in_review": 0,
        "unpublished_changes": 0,
        "published": 1,
        "total": 3,
    }
    assert editor_body["content"]["by_section"] == [
        {
            "id": "sections",
            "label": "Page sections",
            "section": "Page section",
            "href": "/sections",
            "total": 0,
            "to_review": 0,
        },
        {
            "id": "services",
            "label": "Services",
            "section": "Service",
            "href": "/services",
            "total": 0,
            "to_review": 0,
        },
        {
            "id": "projects",
            "label": "Projects",
            "section": "Project",
            "href": "/projects",
            "total": 1,
            "to_review": 1,
        },
        {
            "id": "proof-items",
            "label": "Proof items",
            "section": "Proof item",
            "href": "/proof-items",
            "total": 0,
            "to_review": 0,
        },
        {
            "id": "faqs",
            "label": "FAQs",
            "section": "FAQ",
            "href": "/faqs",
            "total": 2,
            "to_review": 1,
        },
        {
            "id": "legal-pages",
            "label": "Legal pages",
            "section": "Legal page",
            "href": "/legal-pages",
            "total": 0,
            "to_review": 0,
        },
    ]
    assert editor_body["content"]["review_queue"] == {
        "total": 2,
        "items": [
            {
                "id": str(project_id),
                "title": "Editor project",
                "collection": "projects",
                "href": "/projects",
                "status": "draft",
                "section": "Project",
                "owner": None,
                "updated_at": "2026-07-01T12:03:00Z",
            },
            {
                "id": str(draft_faq_id),
                "title": "Editor draft FAQ",
                "collection": "faqs",
                "href": "/faqs",
                "status": "draft",
                "section": "FAQ",
                "owner": "Test user",
                "updated_at": "2026-07-01T12:01:00Z",
            },
        ],
    }
    assert editor_body["approvals"] == {
        "active": 1,
        "next_expiry": (today + timedelta(days=5)).isoformat(),
        "expiring": [
            {
                "id": str(approval_id),
                "record_title": "Editor project",
                "record_kind": "Project approval",
                "href": f"/projects/{project_id}",
                "expires_on": (today + timedelta(days=5)).isoformat(),
                "days_left": 5,
            }
        ],
    }
    assert editor_body["media"] == {"total": 2, "private": 1}

    for statement in statements:
        assert "from enquiries" not in statement
        assert "from invites" not in statement
        assert "from audit_log" not in statement
        assert "count(users.id)" not in statement

    _, admin_headers = await staff_headers(
        db_session,
        private_key,
        role="Admin",
        mfa_enrolled_at=datetime.now(UTC),
    )
    admin_response = await api.client.get(BASE, headers=admin_headers)
    assert admin_response.status_code == 200
    admin_body = admin_response.json()
    assert admin_body["enquiries"] is not None
    assert admin_body["staff"] is not None
    assert admin_body["activity"] is not None
    assert admin_body["recent_activity"] is not None
    assert "expiry_window_days" not in admin_body
    assert "audit" not in admin_body
    assert "totals" not in admin_body["content"]
    assert "collections" not in admin_body["content"]
    assert set(admin_body["content"]) == {
        "pipeline",
        "by_section",
        "review_queue",
    }
    assert set(admin_body["approvals"]) == {
        "active",
        "next_expiry",
        "expiring",
    }
    assert set(admin_body["media"]) == {"total", "private"}
    assert set(admin_body["enquiries"]) == {
        "total",
        "new",
        "in_progress",
        "closed",
        "oldest_unanswered_days",
    }
    assert set(admin_body["staff"]) == {
        "active",
        "mfa_enrolled",
        "pending_invites",
    }
    assert set(admin_body["activity"]) == {
        "publishes",
        "edits",
        "contributors",
        "last_change_at",
    }


async def test_dashboard_pipeline_buckets_and_exclusions(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    draft_id, _, _ = await _faq(db_session, draft_question="Draft FAQ")
    in_review_id, _, _ = await _faq(
        db_session,
        draft_question="In review FAQ",
        draft_state="in_review",
    )
    published_id, _, _ = await _faq(
        db_session,
        draft_question="Published FAQ",
        same_version=True,
    )
    changes_id, _, _ = await _faq(
        db_session,
        published_question="Published older version",
        draft_question="Newer draft version",
        draft_state="in_review",
    )
    await _faq(
        db_session,
        draft_question="Soft deleted draft",
        deleted=True,
    )

    product_id = uuid7()
    product_version_id = uuid7()
    await db_session.execute(
        text("INSERT INTO products (id, slug) VALUES (:id, :slug)"),
        {"id": product_id, "slug": f"product-{product_id.hex}"},
    )
    await db_session.execute(
        text(
            "INSERT INTO product_versions "
            "(id, product_id, version_number, name, summary) "
            "VALUES (:id, :product, 1, 'Product', 'Summary')"
        ),
        {"id": product_version_id, "product": product_id},
    )
    await db_session.execute(
        text("UPDATE products SET draft_version_id = :version WHERE id = :id"),
        {"version": product_version_id, "id": product_id},
    )
    await db_session.flush()

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["pipeline"] == {
        "draft": 1,
        "in_review": 1,
        "unpublished_changes": 1,
        "published": 1,
        "total": 4,
    }
    assert content["review_queue"]["total"] == 3
    assert {item["id"] for item in content["review_queue"]["items"]} == {
        str(draft_id),
        str(in_review_id),
        str(changes_id),
    }
    assert str(published_id) not in response.text
    assert str(product_id) not in response.text


async def test_dashboard_by_section_exact_rows_and_merged_counts(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    category_clean, _, _ = await _category(
        db_session, draft_name="Web", same_version=True
    )
    category_draft, _, _ = await _category(
        db_session, draft_name="Draft category"
    )
    await _service(
        db_session,
        category_id=category_clean,
        draft_title="Draft service",
        draft_state="draft",
    )
    await _service(
        db_session,
        category_id=category_clean,
        draft_title="Published service",
        same_version=True,
    )
    await _project(
        db_session,
        draft_title="Draft project",
    )
    await _faq(
        db_session,
        published_question="Old FAQ",
        draft_question="Newer FAQ draft",
    )
    await _page_section(
        db_session,
        section_key="hero",
        position=1,
    )
    await _legal_page(
        db_session,
        author_id=admin_id,
        page_key="terms",
        draft_title="Terms",
    )
    assert category_draft

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["by_section"] == [
        {
            "id": "sections",
            "label": "Page sections",
            "section": "Page section",
            "href": "/sections",
            "total": 1,
            "to_review": 1,
        },
        {
            "id": "services",
            "label": "Services",
            "section": "Service",
            "href": "/services",
            "total": 4,
            "to_review": 2,
        },
        {
            "id": "projects",
            "label": "Projects",
            "section": "Project",
            "href": "/projects",
            "total": 1,
            "to_review": 1,
        },
        {
            "id": "proof-items",
            "label": "Proof items",
            "section": "Proof item",
            "href": "/proof-items",
            "total": 0,
            "to_review": 0,
        },
        {
            "id": "faqs",
            "label": "FAQs",
            "section": "FAQ",
            "href": "/faqs",
            "total": 1,
            "to_review": 1,
        },
        {
            "id": "legal-pages",
            "label": "Legal pages",
            "section": "Legal page",
            "href": "/legal-pages",
            "total": 1,
            "to_review": 1,
        },
    ]
    for row in content["by_section"]:
        assert set(row) == {
            "id",
            "label",
            "section",
            "href",
            "total",
            "to_review",
        }
    pipeline = content["pipeline"]
    assert pipeline["total"] == 8
    assert pipeline["published"] == 2
    assert pipeline["draft"] == 5
    assert pipeline["in_review"] == 0
    assert pipeline["unpublished_changes"] == 1
    non_published = (
        pipeline["draft"]
        + pipeline["in_review"]
        + pipeline["unpublished_changes"]
    )
    assert sum(row["to_review"] for row in content["by_section"]) == non_published
    assert content["review_queue"]["total"] == non_published


async def test_dashboard_review_queue_titles_owner_status_and_scope(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    admin_id, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)

    owner_id = await create_profile(
        db_session,
        role="Editor",
        name="Queue Owner",
        email="queue.owner@example.test",
    )
    base = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    created: list[tuple[UUID, datetime]] = []

    def stamp(index: int) -> datetime:
        return base + timedelta(minutes=index)

    category_id, _, _ = await _category(
        db_session,
        draft_name="Category draft name",
        updated_at=stamp(0),
        updated_by=owner_id,
    )
    created.append((category_id, stamp(0)))

    service_draft_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        draft_title="Service draft title",
        draft_state="in_review",
        updated_at=stamp(1),
    )
    created.append((service_draft_id, stamp(1)))

    service_fallback_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        draft_title=None,
        published_title="Service published fallback",
        updated_at=stamp(2),
    )
    created.append((service_fallback_id, stamp(2)))

    project_draft_id, _, _ = await _project(
        db_session,
        draft_title="Project draft title",
        updated_at=stamp(3),
    )
    created.append((project_draft_id, stamp(3)))

    service_changes_id, _, _ = await _service(
        db_session,
        category_id=category_id,
        published_title="Service published title",
        draft_title="Service newer draft title",
        draft_state="in_review",
        updated_at=stamp(4),
        updated_by=owner_id,
    )
    created.append((service_changes_id, stamp(4)))

    for index, kind in enumerate(("figure", "testimonial", "logo"), start=5):
        proof_id, _, _ = await _proof(
            db_session,
            kind=kind,
            updated_at=stamp(index),
        )
        created.append((proof_id, stamp(index)))

    faq_id, _, _ = await _faq(
        db_session,
        draft_question="FAQ draft question?",
        updated_at=stamp(8),
        updated_by=owner_id,
    )
    created.append((faq_id, stamp(8)))

    legal_id, _, _ = await _legal_page(
        db_session,
        author_id=admin_id,
        page_key="terms",
        draft_title="Terms draft title",
        updated_at=stamp(9),
    )
    created.append((legal_id, stamp(9)))

    section_id, _, _ = await _page_section(
        db_session,
        section_key="hero",
        position=1,
        updated_at=stamp(10),
        updated_by=owner_id,
    )
    created.append((section_id, stamp(10)))

    published_clean_id, _, _ = await _faq(
        db_session,
        draft_question="Published clean FAQ",
        same_version=True,
        updated_at=stamp(20),
    )
    deleted_id, _, _ = await _faq(
        db_session,
        draft_question="Deleted draft FAQ",
        deleted=True,
        updated_at=stamp(21),
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == len(created) == 11
    items = queue["items"]
    assert len(items) == 11
    expected_order = sorted(
        created,
        key=lambda pair: (pair[1], str(pair[0])),
        reverse=True,
    )
    assert [item["id"] for item in items] == [
        str(item_id) for item_id, _ in expected_order
    ]
    for item in items:
        assert set(item) == {
            "id",
            "title",
            "collection",
            "href",
            "status",
            "section",
            "owner",
            "updated_at",
        }

    by_id = {item["id"]: item for item in items}
    assert by_id[str(category_id)] == {
        "id": str(category_id),
        "title": "Category draft name",
        "collection": "service-categories",
        "href": "/services",
        "status": "draft",
        "section": "Service",
        "owner": "Queue Owner",
        "updated_at": "2026-12-10T12:00:00Z",
    }
    assert by_id[str(service_draft_id)] == {
        "id": str(service_draft_id),
        "title": "Service draft title",
        "collection": "services",
        "href": "/services",
        "status": "in_review",
        "section": "Service",
        "owner": None,
        "updated_at": "2026-12-10T12:01:00Z",
    }
    assert by_id[str(service_fallback_id)]["title"] == (
        "Service published fallback"
    )
    assert by_id[str(service_fallback_id)]["collection"] == "services"
    assert by_id[str(service_fallback_id)]["status"] == "draft"
    assert by_id[str(project_draft_id)]["title"] == "Project draft title"
    assert by_id[str(project_draft_id)]["section"] == "Project"
    assert by_id[str(project_draft_id)]["href"] == "/projects"
    assert by_id[str(service_changes_id)]["title"] == (
        "Service newer draft title"
    )
    assert by_id[str(service_changes_id)]["collection"] == "services"
    assert by_id[str(service_changes_id)]["section"] == "Service"
    assert by_id[str(service_changes_id)]["href"] == "/services"
    assert by_id[str(service_changes_id)]["status"] == "in_review"
    assert by_id[str(service_changes_id)]["owner"] == "Queue Owner"
    proof_titles = sorted(
        by_id[str(item_id)]["title"]
        for item_id, _ in created[5:8]
    )
    assert proof_titles == ["Figure", "Logo", "Testimonial"]
    for item_id, _ in created[5:8]:
        assert by_id[str(item_id)]["section"] == "Proof item"
        assert by_id[str(item_id)]["href"] == "/proof-items"
    assert by_id[str(faq_id)]["title"] == "FAQ draft question?"
    assert by_id[str(faq_id)]["owner"] == "Queue Owner"
    assert by_id[str(legal_id)]["title"] == "Terms draft title"
    assert by_id[str(legal_id)]["section"] == "Legal page"
    assert by_id[str(legal_id)]["href"] == "/legal-pages"
    assert by_id[str(section_id)]["title"] == "Hero"
    assert by_id[str(section_id)]["section"] == "Page section"
    assert by_id[str(section_id)]["href"] == "/sections"
    assert by_id[str(section_id)]["owner"] == "Queue Owner"
    assert str(published_clean_id) not in response.text
    assert str(deleted_id) not in response.text
    assert "queue.owner@example.test" not in response.text


async def test_dashboard_review_queue_page_section_title_map(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    labels = {
        "hero": "Hero",
        "proof_figures": "Proof figures",
        "services": "Services",
        "not_sure": "Not sure",
        "featured_work": "Featured work",
        "how_we_work": "How we work",
        "about": "About",
        "testimonials": "Testimonials",
        "faqs": "FAQs",
        "contact": "Contact",
    }
    base = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    created: dict[str, UUID] = {}
    for index, key in enumerate(labels):
        section_id, _, _ = await _page_section(
            db_session,
            section_key=key,
            position=index + 1,
            updated_at=base + timedelta(minutes=index),
        )
        created[key] = section_id

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["pipeline"]["draft"] == 10
    assert content["pipeline"]["total"] == 10
    assert content["by_section"][0]["total"] == 10
    assert content["by_section"][0]["to_review"] == 10
    assert content["review_queue"]["total"] == 10
    by_id = {
        item["id"]: item for item in content["review_queue"]["items"]
    }
    for key, label in labels.items():
        item = by_id[str(created[key])]
        assert item["title"] == label
        assert item["collection"] == "page-sections"
        assert item["section"] == "Page section"
        assert item["href"] == "/sections"


async def test_dashboard_review_queue_cap_order_and_total(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    base = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    records: list[tuple[UUID, datetime]] = []
    for index in range(55):
        if index < 53:
            updated_at = base + timedelta(seconds=index)
        else:
            updated_at = base + timedelta(seconds=60)
        if index % 2 == 0:
            item_id, _, _ = await _faq(
                db_session,
                draft_question=f"FAQ {index}",
                updated_at=updated_at,
            )
        else:
            item_id, _, _ = await _project(
                db_session,
                draft_title=f"Project {index}",
                updated_at=updated_at,
            )
        records.append((item_id, updated_at))

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == 55
    assert len(queue["items"]) == 50
    expected = sorted(
        records,
        key=lambda pair: (pair[1], str(pair[0])),
        reverse=True,
    )
    assert [item["id"] for item in queue["items"]] == [
        str(item_id) for item_id, _ in expected[:50]
    ]
    shown = {item["id"] for item in queue["items"]}
    for item_id, _ in expected[50:]:
        assert str(item_id) not in shown


async def test_dashboard_review_queue_seeded_versionless_legal_titles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    rows = (
        await db_session.execute(
            text(
                "SELECT id, page_key FROM legal_pages "
                "WHERE page_key IN ('privacy', 'cookies', 'terms', 'accessibility') "
                "AND deleted_at IS NULL"
            )
        )
    ).all()
    assert {row.page_key for row in rows} == {
        "privacy",
        "cookies",
        "terms",
        "accessibility",
    }

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    by_id = {item["id"]: item for item in queue["items"]}
    for row in rows:
        item = by_id[str(row.id)]
        assert item["title"] == row.page_key
        assert item["collection"] == "legal-pages"
        assert item["href"] == "/legal-pages"
        assert item["section"] == "Legal page"
        assert item["status"] == "draft"


async def test_dashboard_review_queue_versionless_identity_fallbacks(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    _, headers = await staff_headers(
        db_session,
        private_key,
        role="Editor",
        mfa_enrolled_at=datetime.now(UTC),
    )
    await _hide_seed_content(db_session)
    base = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)

    service_id = uuid7()
    service_slug = f"versionless-service-{service_id.hex}"
    category_id = uuid7()
    category_slug = f"versionless-category-{category_id.hex}"
    project_id = uuid7()
    project_slug = f"versionless-project-{project_id.hex}"
    faq_id = uuid7()
    section_id = uuid7()
    proof_id = uuid7()

    await db_session.execute(
        text(
            "INSERT INTO services (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": service_id,
            "slug": service_slug,
            "updated_at": base + timedelta(minutes=1),
        },
    )
    await db_session.execute(
        text(
            "INSERT INTO service_categories (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": category_id,
            "slug": category_slug,
            "updated_at": base + timedelta(minutes=2),
        },
    )
    await db_session.execute(
        text(
            "INSERT INTO projects (id, slug, updated_at) "
            "VALUES (:id, :slug, :updated_at)"
        ),
        {
            "id": project_id,
            "slug": project_slug,
            "updated_at": base + timedelta(minutes=3),
        },
    )
    await db_session.execute(
        text("INSERT INTO faqs (id, updated_at) VALUES (:id, :updated_at)"),
        {"id": faq_id, "updated_at": base + timedelta(minutes=4)},
    )
    await db_session.execute(
        text(
            "INSERT INTO page_sections (id, section_key, position, updated_at) "
            "VALUES (:id, 'hero', 1, :updated_at)"
        ),
        {"id": section_id, "updated_at": base + timedelta(minutes=5)},
    )
    await db_session.execute(
        text(
            "INSERT INTO proof_items (id, kind, updated_at) "
            "VALUES (:id, 'figure', :updated_at)"
        ),
        {"id": proof_id, "updated_at": base + timedelta(minutes=6)},
    )

    response = await api.client.get(BASE, headers=headers)
    assert response.status_code == 200
    queue = response.json()["content"]["review_queue"]
    assert queue["total"] == 6
    by_id = {item["id"]: item for item in queue["items"]}
    expected_titles = {
        str(service_id): service_slug,
        str(category_id): category_slug,
        str(project_id): project_slug,
        str(faq_id): "",
        str(section_id): "Hero",
        str(proof_id): "Figure",
    }
    for item_id, title in expected_titles.items():
        assert by_id[item_id]["title"] == title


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
            "record_title": "Approved project title",
            "record_kind": "Project approval",
            "href": f"/projects/{project_id}",
            "expires_on": today.isoformat(),
            "days_left": 0,
        },
        {
            "id": str(expiring_proof_approval),
            "record_title": "Testimonial",
            "record_kind": "Proof approval",
            "href": f"/proof-items/{proof_id}",
            "expires_on": (today + timedelta(days=14)).isoformat(),
            "days_left": 14,
        },
    ]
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


async def test_dashboard_openapi_contract() -> None:
    spec = yaml.safe_load(SPEC_PATH.read_text())
    operation = spec["paths"]["/api/v1/admin/dashboard"]["get"]
    assert operation["tags"] == ["Admin dashboard"]
    assert operation["security"] == [{"bearerAuth": []}]
    assert operation["x-required-role"] == "Editor/Admin"
    assert operation["x-requires-mfa"] is True
    assert operation["parameters"] == [
        {
            "name": "window_days",
            "in": "query",
            "required": False,
            "description": (
                "Activity window in days. Applies only to the activity block."
            ),
            "schema": {
                "type": "integer",
                "minimum": 1,
                "maximum": 365,
                "default": 30,
            },
        }
    ]
    assert set(operation["responses"]) >= {
        "200",
        "401",
        "403",
        "422",
    }
    assert operation["responses"]["401"]["$ref"] == (
        "#/components/responses/Unauthorized"
    )
    assert operation["responses"]["403"]["$ref"] == (
        "#/components/responses/Forbidden"
    )
    assert operation["responses"]["422"]["$ref"] == (
        "#/components/responses/Validation"
    )
    ok = operation["responses"]["200"]
    assert set(ok["headers"]) >= {"Cache-Control", "X-Robots-Tag", "X-Request-ID"}
    media_type = ok["content"]["application/json"]
    assert media_type["schema"]["$ref"] == "#/components/schemas/DashboardSummary"

    schemas = spec["components"]["schemas"]
    summary = schemas["DashboardSummary"]
    assert set(summary["required"]) == {
        "generated_at",
        "window_days",
        "content",
        "approvals",
        "media",
        "enquiries",
        "staff",
        "activity",
        "recent_activity",
    }
    assert set(summary["properties"]) == set(summary["required"])
    assert "expiry_window_days" not in summary["properties"]
    for block, ref in (
        ("enquiries", "DashboardEnquiries"),
        ("staff", "DashboardStaff"),
        ("activity", "DashboardActivity"),
    ):
        assert summary["properties"][block]["oneOf"] == [
            {"$ref": f"#/components/schemas/{ref}"},
            {"type": "null"},
        ]
    assert summary["properties"]["recent_activity"]["oneOf"] == [
        {
            "type": "array",
            "items": {"$ref": "#/components/schemas/DashboardRecentActivity"},
        },
        {"type": "null"},
    ]
    assert summary["properties"]["content"]["$ref"] == (
        "#/components/schemas/DashboardContent"
    )
    assert summary["properties"]["approvals"]["$ref"] == (
        "#/components/schemas/DashboardApprovals"
    )
    assert summary["properties"]["media"]["$ref"] == (
        "#/components/schemas/DashboardMedia"
    )

    pipeline = schemas["DashboardPipeline"]
    assert set(pipeline["required"]) == {
        "draft",
        "in_review",
        "unpublished_changes",
        "published",
        "total",
    }
    section_row = schemas["DashboardSectionRow"]
    assert set(section_row["required"]) == {
        "id",
        "label",
        "section",
        "href",
        "total",
        "to_review",
    }
    queue = schemas["DashboardReviewQueue"]
    assert set(queue["required"]) == {"total", "items"}
    queue_item = schemas["DashboardReviewQueueItem"]
    assert set(queue_item["required"]) == {
        "id",
        "title",
        "collection",
        "href",
        "status",
        "section",
        "owner",
        "updated_at",
    }
    assert set(queue_item["properties"]["collection"]["enum"]) == {
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "legal-pages",
    }
    assert set(queue_item["properties"]["status"]["enum"]) == {
        "draft",
        "in_review",
    }
    assert queue_item["properties"]["owner"]["type"] == ["string", "null"]

    approvals = schemas["DashboardApprovals"]
    assert set(approvals["required"]) == {
        "active",
        "next_expiry",
        "expiring",
    }
    expiring_item = schemas["DashboardExpiringApproval"]
    assert set(expiring_item["required"]) == {
        "id",
        "record_title",
        "record_kind",
        "href",
        "expires_on",
        "days_left",
    }
    assert expiring_item["properties"]["record_kind"]["enum"] == [
        "Project approval",
        "Proof approval",
    ]
    assert schemas["DashboardMedia"]["required"] == ["total", "private"]
    assert set(schemas["DashboardEnquiries"]["required"]) == {
        "total",
        "new",
        "in_progress",
        "closed",
        "oldest_unanswered_days",
    }
    assert set(schemas["DashboardStaff"]["required"]) == {
        "active",
        "mfa_enrolled",
        "pending_invites",
    }
    assert set(schemas["DashboardPendingInvite"]["required"]) == {
        "id",
        "name",
        "email",
        "role",
        "expires_at",
    }
    assert set(schemas["DashboardActivity"]["required"]) == {
        "publishes",
        "edits",
        "contributors",
        "last_change_at",
    }
    assert set(schemas["DashboardRecentActivity"]["required"]) == {
        "id",
        "summary",
        "actor",
        "created_at",
    }
    example = DashboardSummary.model_validate(media_type["example"])
    assert example.window_days == 30
    assert example.generated_at.tzinfo is not None
