"""Dashboard summary contract tests."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.features.dashboard.service as dashboard_service
from app.db.ids import uuid7

BASE = "/api/v1/admin/dashboard"

SPEC_PATH = Path(__file__).parents[1] / "docs" / "openapi.yaml"

LONDON = ZoneInfo("Europe/London")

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
