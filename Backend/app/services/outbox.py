"""Transactional outbox enqueue and delivery.

A submission inserts the enquiry and both outbox rows in one transaction; the
worker is the only code that calls the email provider. Rows are claimed with
``FOR UPDATE SKIP LOCKED``, then sent after the claim commits, so no email is
attempted before the enquiry is durable. Failures record an attempt and an
exponential retry time; after the last attempt the row is ``failed`` and one
safe log line is written for Sentry.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

import httpx
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.observability import capture_permanent_outbox_failure
from app.models import EmailOutbox, Enquiry
from app.services.email_templates import (
    RenderedEmail,
    render_internal_alert,
    render_visitor_confirmation,
)

logger = logging.getLogger(__name__)

RESEND_ENDPOINT = "https://api.resend.com/emails"
RESEND_TIMEOUT_SECONDS = 10
DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_LEASE_SECONDS = 300
DEFAULT_BACKOFF_BASE_SECONDS = 60
DEFAULT_BACKOFF_MAX_SECONDS = 6 * 60 * 60


class OutboxConfigurationError(Exception):
    """The deployment is missing a value the outbox needs; safe to classify."""


class EmailDeliveryError(Exception):
    """A provider send failed with a safe, non-personal description."""


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str | None
    reply_to: str | None


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


@dataclass(frozen=True)
class DeliveryReport:
    claimed: int = 0
    sent: int = 0
    retrying: int = 0
    failed: int = 0


class ResendEmailSender:
    def __init__(
        self,
        *,
        api_key: str,
        from_email: str,
        timeout: float = RESEND_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._from_email = from_email
        self._timeout = timeout
        self._client = client

    async def send(self, message: EmailMessage) -> None:
        payload: dict[str, object] = {
            "from": self._from_email,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text,
        }
        if message.html:
            payload["html"] = message.html
        if message.reply_to:
            payload["reply_to"] = message.reply_to
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            if self._client is not None:
                response = await self._client.post(
                    RESEND_ENDPOINT,
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        RESEND_ENDPOINT, json=payload, headers=headers
                    )
        except httpx.HTTPError as exc:
            raise EmailDeliveryError("resend_transport_error") from exc
        if response.is_error:
            raise EmailDeliveryError(f"resend_status_{response.status_code}")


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


@dataclass(frozen=True)
class _ClaimedMessage:
    id: UUID
    kind: str
    to: str
    subject: str
    text: str
    html: str | None
    reply_to: str | None


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, EmailDeliveryError):
        return str(exc)[:200]
    return type(exc).__name__


def backoff_seconds(
    attempts: int,
    *,
    base_seconds: int = DEFAULT_BACKOFF_BASE_SECONDS,
    max_seconds: int = DEFAULT_BACKOFF_MAX_SECONDS,
) -> int:
    if attempts < 1:
        return base_seconds
    return min(base_seconds * (2 ** (attempts - 1)), max_seconds)


async def _claim(
    session: AsyncSession, *, now: datetime, limit: int, lease_seconds: int
) -> list[_ClaimedMessage]:
    due = or_(
        and_(
            EmailOutbox.status == "pending",
            or_(
                EmailOutbox.next_attempt_at.is_(None),
                EmailOutbox.next_attempt_at <= now,
            ),
        ),
        and_(
            EmailOutbox.status == "processing",
            EmailOutbox.next_attempt_at.is_not(None),
            EmailOutbox.next_attempt_at <= now,
        ),
    )
    query = (
        select(EmailOutbox)
        .where(due)
        .order_by(EmailOutbox.created_at, EmailOutbox.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    rows = (await session.execute(query)).scalars().all()
    claimed = [
        _ClaimedMessage(
            id=row.id,
            kind=row.kind,
            to=row.recipient,
            subject=row.subject,
            text=row.text_body,
            html=row.html_body,
            reply_to=row.reply_to,
        )
        for row in rows
    ]
    if not rows:
        await session.commit()
        return []
    ids = [row.id for row in rows]
    await session.execute(
        update(EmailOutbox)
        .where(EmailOutbox.id.in_(ids))
        .values(
            status="processing",
            attempts=EmailOutbox.attempts + 1,
            next_attempt_at=now + timedelta(seconds=lease_seconds),
        )
    )
    await session.commit()
    return claimed


async def _record_sent(session: AsyncSession, outbox_id: UUID) -> None:
    await session.execute(
        update(EmailOutbox)
        .where(EmailOutbox.id == outbox_id)
        .values(
            status="sent",
            sent_at=_now(),
            next_attempt_at=None,
            last_error=None,
        )
    )
    await session.commit()


async def _record_failure(
    session: AsyncSession,
    outbox_id: UUID,
    exc: Exception,
    *,
    now: datetime,
    max_attempts: int,
    backoff_base_seconds: int,
    backoff_max_seconds: int,
) -> bool:
    attempts = await session.scalar(
        select(EmailOutbox.attempts).where(EmailOutbox.id == outbox_id)
    )
    attempts = int(attempts or 1)
    permanent = attempts >= max_attempts
    values: dict[str, object] = {
        "last_error": _safe_error(exc),
        "status": "failed" if permanent else "pending",
        "next_attempt_at": None
        if permanent
        else now
        + timedelta(
            seconds=backoff_seconds(
                attempts,
                base_seconds=backoff_base_seconds,
                max_seconds=backoff_max_seconds,
            )
        ),
    }
    await session.execute(
        update(EmailOutbox).where(EmailOutbox.id == outbox_id).values(**values)
    )
    await session.commit()
    return permanent


async def deliver_pending(
    session: AsyncSession,
    sender: EmailSender,
    *,
    now: datetime | None = None,
    limit: int = 20,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
    backoff_base_seconds: int = DEFAULT_BACKOFF_BASE_SECONDS,
    backoff_max_seconds: int = DEFAULT_BACKOFF_MAX_SECONDS,
) -> DeliveryReport:
    current = now or _now()
    if limit < 1:
        return DeliveryReport()
    claimed = await _claim(
        session, now=current, limit=limit, lease_seconds=lease_seconds
    )
    sent = retrying = failed = 0
    for message in claimed:
        try:
            await sender.send(
                EmailMessage(
                    to=message.to,
                    subject=message.subject,
                    text=message.text,
                    html=message.html,
                    reply_to=message.reply_to,
                )
            )
        except Exception as exc:  # noqa: BLE001 - every send failure is recorded
            permanent = await _record_failure(
                session,
                message.id,
                exc,
                now=current,
                max_attempts=max_attempts,
                backoff_base_seconds=backoff_base_seconds,
                backoff_max_seconds=backoff_max_seconds,
            )
            if permanent:
                failed += 1
                logger.error(
                    "email delivery permanently failed outbox_id=%s kind=%s "
                    "error_type=%s",
                    message.id,
                    message.kind,
                    type(exc).__name__,
                    extra={
                        "event": "email_delivery_failed",
                        "outbox_id": str(message.id),
                        "kind": message.kind,
                        "error_type": type(exc).__name__,
                    },
                )
                capture_permanent_outbox_failure(
                    outbox_id=str(message.id),
                    kind=message.kind,
                    error_type=type(exc).__name__,
                )
            else:
                retrying += 1
                logger.warning(
                    "email delivery failed; retry scheduled outbox_id=%s "
                    "kind=%s error_type=%s",
                    message.id,
                    message.kind,
                    type(exc).__name__,
                    extra={
                        "event": "email_delivery_retry",
                        "outbox_id": str(message.id),
                        "kind": message.kind,
                        "error_type": type(exc).__name__,
                    },
                )
        else:
            await _record_sent(session, message.id)
            sent += 1
    return DeliveryReport(
        claimed=len(claimed), sent=sent, retrying=retrying, failed=failed
    )
