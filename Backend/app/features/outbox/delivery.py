"""Outbox claim, retry and delivery worker."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.observability import capture_permanent_outbox_failure
from app.db.models import EmailOutbox
from app.features.outbox.sender import (
    DeliveryReport,
    EmailDeliveryError,
    EmailMessage,
    EmailSender,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_LEASE_SECONDS = 300
DEFAULT_BACKOFF_BASE_SECONDS = 60
DEFAULT_BACKOFF_MAX_SECONDS = 6 * 60 * 60


def _now() -> datetime:
    return datetime.now(UTC)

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
