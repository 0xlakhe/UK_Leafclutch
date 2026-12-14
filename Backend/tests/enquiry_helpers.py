"""Fixtures and fakes for enquiry tests; nothing here reaches the network."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from tests.auth_helpers import create_profile

NOTIFY_EMAIL = "enquiries@example.test"
FALLBACK_EMAIL = "hello@example.test"


class FakeTurnstileVerifier:
    """Accepts a fixed token set and records verification attempts."""

    def __init__(self, accepted: set[str] | None = None) -> None:
        self.accepted = accepted if accepted is not None else {"valid-token"}
        self.calls: list[tuple[str, str | None]] = []
        self.unavailable = False

    async def verify(self, token: str, remote_ip: str | None = None) -> bool:
        from app.features.enquiries.turnstile import TurnstileUnavailable

        self.calls.append((token, remote_ip))
        if self.unavailable:
            raise TurnstileUnavailable("turnstile unavailable")
        return token in self.accepted


async def publish_privacy(
    session: AsyncSession, *, version_number: int = 1
) -> UUID:
    """Create an approved privacy version and make it the published notice."""
    author_id = await create_profile(session, role="Editor")
    approver_id = await create_profile(session, role="Admin")
    page_id = await session.scalar(
        text("SELECT id FROM legal_pages WHERE page_key = 'privacy'")
    )
    assert page_id is not None
    version_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO legal_page_versions "
            "(id, legal_page_id, version_number, title, body, effective_on, "
            "author_id, approver_id, approved_at) "
            "VALUES (:id, :page, :number, 'Privacy notice', 'Body', "
            "CURRENT_DATE, :author, :approver, now())"
        ),
        {
            "id": version_id,
            "page": page_id,
            "number": version_number,
            "author": author_id,
            "approver": approver_id,
        },
    )
    await session.execute(
        text(
            "UPDATE legal_pages SET published_version_id = :version "
            "WHERE id = :page"
        ),
        {"version": version_id, "page": page_id},
    )
    await session.flush()
    return version_id


async def publish_service(session: AsyncSession, *, title: str = "Web development") -> UUID:
    """Create a published category and service, returning the service id."""
    category_id = uuid7()
    category_version_id = uuid7()
    await session.execute(
        text("INSERT INTO service_categories (id, slug) VALUES (:id, :slug)"),
        {"id": category_id, "slug": f"category-{category_id.hex}"},
    )
    await session.execute(
        text(
            "INSERT INTO service_category_versions "
            "(id, service_category_id, version_number, name) "
            "VALUES (:id, :category, 1, 'Web')"
        ),
        {"id": category_version_id, "category": category_id},
    )
    await session.execute(
        text(
            "UPDATE service_categories SET published_version_id = :version "
            "WHERE id = :category"
        ),
        {"version": category_version_id, "category": category_id},
    )

    service_id = uuid7()
    service_version_id = uuid7()
    await session.execute(
        text("INSERT INTO services (id, slug) VALUES (:id, :slug)"),
        {"id": service_id, "slug": f"service-{service_id.hex}"},
    )
    await session.execute(
        text(
            "INSERT INTO service_versions "
            "(id, service_id, version_number, service_category_id, title, "
            "short_description) "
            "VALUES (:id, :service, 1, :category, :title, 'Short description')"
        ),
        {
            "id": service_version_id,
            "service": service_id,
            "category": category_id,
            "title": title,
        },
    )
    await session.execute(
        text(
            "UPDATE services SET published_version_id = :version "
            "WHERE id = :service"
        ),
        {"version": service_version_id, "service": service_id},
    )
    await session.flush()
    return service_id


def enquiry_payload(version_id: UUID, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Alex Example",
        "email": "alex@example.co.uk",
        "company": "Example Ltd",
        "service_id": None,
        "message": "We need a new website.",
        "consent": True,
        "consent_notice_version_id": str(version_id),
        "source_page": "/",
        "honeypot": "",
        "turnstile_token": "valid-token",
    }
    payload.update(overrides)
    return payload


async def create_enquiry(
    session: AsyncSession,
    *,
    privacy_version_id: UUID | None = None,
    name: str = "Visitor Name",
    email: str = "visitor@example.test",
    company: str | None = "Visitor Ltd",
    message: str = "Please contact me.",
    service_label: str = "Not sure",
    status: str = "New",
    created_at: datetime | None = None,
    first_replied_at: datetime | None = None,
) -> tuple[UUID, UUID]:
    """Insert an enquiry directly; returns (id, privacy version id)."""
    version_id = privacy_version_id or await publish_privacy(session)
    enquiry_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO enquiries "
            "(id, name, email, company, service_label, message, source_page, "
            "consent_notice_version_id, consent_notice_version_label, status, "
            "first_replied_at, created_at) "
            "VALUES (:id, :name, :email, :company, :service_label, :message, "
            "'/contact', :consent, 'Version 1', :status, :first_replied_at, "
            "COALESCE(:created_at, now()))"
        ),
        {
            "id": enquiry_id,
            "name": name,
            "email": email,
            "company": company,
            "service_label": service_label,
            "message": message,
            "consent": version_id,
            "status": status,
            "first_replied_at": first_replied_at,
            "created_at": created_at,
        },
    )
    return enquiry_id, version_id


async def create_note(
    session: AsyncSession,
    enquiry_id: UUID,
    *,
    author_id: UUID | None = None,
    body: str = "Internal note.",
) -> UUID:
    note_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO enquiry_notes (id, enquiry_id, author_user_id, body) "
            "VALUES (:id, :enquiry, :author, :body)"
        ),
        {"id": note_id, "enquiry": enquiry_id, "author": author_id, "body": body},
    )
    return note_id


async def create_outbox(
    session: AsyncSession,
    enquiry_id: UUID,
    *,
    kind: str = "enquiry_confirmation",
    status: str = "pending",
    attempts: int = 0,
    next_attempt_at: datetime | None = None,
    last_error: str | None = None,
    sent_at: datetime | None = None,
    created_at: datetime | None = None,
    recipient: str = "visitor@example.test",
    text_body: str = "Body",
) -> UUID:
    outbox_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO email_outbox "
            "(id, kind, recipient, subject, text_body, status, attempts, "
            "next_attempt_at, last_error, sent_at, created_at, enquiry_id) "
            "VALUES (:id, :kind, :recipient, 'Subject', :text_body, "
            ":status, :attempts, :next_attempt_at, :last_error, :sent_at, "
            "COALESCE(:created_at, now()), :enquiry)"
        ),
        {
            "id": outbox_id,
            "kind": kind,
            "recipient": recipient,
            "text_body": text_body,
            "status": status,
            "attempts": attempts,
            "next_attempt_at": next_attempt_at,
            "last_error": last_error,
            "sent_at": sent_at,
            "created_at": created_at,
            "enquiry": enquiry_id,
        },
    )
    return outbox_id


async def count(session: AsyncSession, table: str) -> int:
    return int(await session.scalar(text(f"SELECT count(*) FROM {table}")) or 0)


def utc_now() -> datetime:
    return datetime.now(UTC)
