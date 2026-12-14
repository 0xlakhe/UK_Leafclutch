"""Enqueue enquiry emails in the transactional outbox."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import EmailOutbox, Enquiry
from app.features.outbox.sender import OutboxConfigurationError
from app.features.outbox.templates import (
    RenderedEmail,
    render_internal_alert,
    render_visitor_confirmation,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _admin_url(enquiry_id: UUID) -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}/admin/enquiries/{enquiry_id}"


def _outbox_row(
    enquiry: Enquiry,
    *,
    kind: str,
    recipient: str,
    reply_to: str | None,
    rendered: RenderedEmail,
) -> EmailOutbox:
    return EmailOutbox(
        kind=kind,
        recipient=recipient,
        reply_to=reply_to,
        subject=rendered.subject,
        text_body=rendered.text,
        html_body=rendered.html,
        template_data={
            "enquiry_id": str(enquiry.id),
            "service_label": enquiry.service_label,
            "consent_notice_version_label": enquiry.consent_notice_version_label,
        },
        enquiry_id=enquiry.id,
    )


def enqueue_enquiry_emails(
    session: AsyncSession, enquiry: Enquiry
) -> list[EmailOutbox]:
    """Add the visitor confirmation and internal alert to the open transaction.

    Callers must have flushed the enquiry so its id exists. The caller commits
    the enquiry and these rows together.
    """
    settings = get_settings()
    notify_email = settings.enquiry_notify_email or settings.email_reply_to
    if not notify_email:
        raise OutboxConfigurationError(
            "ENQUIRY_NOTIFY_EMAIL or EMAIL_REPLY_TO is not configured"
        )

    admin_url = _admin_url(enquiry.id)
    confirmation = _outbox_row(
        enquiry,
        kind="enquiry_confirmation",
        recipient=enquiry.email,
        reply_to=settings.email_reply_to,
        rendered=render_visitor_confirmation(enquiry),
    )
    alert = _outbox_row(
        enquiry,
        kind="enquiry_internal_alert",
        recipient=notify_email,
        reply_to=enquiry.email,
        rendered=render_internal_alert(enquiry, admin_url=admin_url),
    )
    session.add_all([confirmation, alert])
    return [confirmation, alert]
