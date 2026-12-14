"""Append-only audit writes, the bounded admin read and retention.

Callers pass only metadata, and ``record_audit`` applies the same sensitive-key
and value filter as the admin read before inserting. Raw emails, message and
note bodies, tokens, passwords, non-email hashes, TOTP secrets and recovery
codes are never persisted. A structured ``email_hash`` that is exactly a
lowercase 64-character SHA-256 digest is kept on write so failed sign-in rows
retain their correlation value; the admin read still hides it. The read is
always limited to the last 12 months; the retention job is the only code
allowed to delete audit rows, under the transaction-local
``leafclutch.audit_retention`` exception.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import decode_cursor, encode_cursor
from app.core.time import months_before, utc_now
from app.db.models import AuditLog, User
from app.features.audit.schemas import AuditEntry
from app.features.users.schemas import UserSummary

AUDIT_RETENTION_MONTHS = 12
_REDACTED = "[Filtered]"
_SENSITIVE_METADATA_KEY_PARTS = (
    "email",
    "token",
    "secret",
    "password",
    "hash",
    "message",
    "body",
    "note",
    "recipient",
    "recovery",
    "credential",
    "totp",
)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_HASH = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_EMAIL_HASH_DIGEST = re.compile(r"^[a-f0-9]{64}$")
_KEY_VALUE_SECRET = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|"
    r"email|recipient)\s*=\s*[^&\s,;]+"
)


def _redact_text(value: str) -> str:
    value = _BEARER.sub("Bearer [Filtered]", value)
    value = _KEY_VALUE_SECRET.sub(
        lambda match: f"{match.group(1)}={_REDACTED}", value
    )
    value = _EMAIL.sub(_REDACTED, value)
    return _HASH.sub(_REDACTED, value)


def _is_sensitive_metadata_key(key: str) -> bool:
    lowered = key.lower()
    # Identifiers are legitimate metadata even when their name contains a
    # sensitive word, such as ``note_id`` or ``message_id``.
    if lowered == "id" or lowered.endswith("_id"):
        return False
    return any(part in lowered for part in _SENSITIVE_METADATA_KEY_PARTS)


def _redact_metadata(
    value: Any, *, key: str | None = None, preserve_email_hash: bool = False
) -> Any:
    if (
        key is not None
        and preserve_email_hash
        and key.lower() == "email_hash"
        and isinstance(value, str)
        and _EMAIL_HASH_DIGEST.fullmatch(value)
    ):
        # Failed sign-in correlation needs the structured digest on write. The
        # admin read still filters it; direct database access is the boundary.
        return value
    if key is not None and _is_sensitive_metadata_key(key):
        return _REDACTED
    if isinstance(value, dict):
        return {
            item_key: _redact_metadata(
                item_value,
                key=str(item_key),
                preserve_email_hash=preserve_email_hash,
            )
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _redact_metadata(item, preserve_email_hash=preserve_email_hash)
            for item in value
        ]
    if isinstance(value, str):
        return _redact_text(value)
    return value


def audit_cutoff(now: datetime | None = None) -> datetime:
    """The oldest instant the admin read and retention may keep."""
    return months_before(now or utc_now(), AUDIT_RETENTION_MONTHS)


async def record_audit(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    summary: str,
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    changes: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    created_at: datetime | None = None,
) -> AuditLog:
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        summary=_redact_text(summary),
        changes=_redact_metadata(changes or {}, preserve_email_hash=True),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    if created_at is not None:
        entry.created_at = created_at
    session.add(entry)
    return entry


async def list_audit_entries(
    session: AsyncSession,
    *,
    actor_id: UUID | None = None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    cursor: str | None = None,
    limit: int = 20,
    now: datetime | None = None,
) -> tuple[list[AuditEntry], str | None]:
    """Newest-first metadata list, never older than the 12-month window."""
    cutoff = audit_cutoff(now)
    query = (
        select(AuditLog, User.name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.created_at >= cutoff)
    )
    if actor_id is not None:
        query = query.where(AuditLog.actor_user_id == actor_id)
    if entity_type is not None:
        query = query.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        query = query.where(AuditLog.entity_id == entity_id)
    if date_from is not None:
        start = datetime.combine(date_from, time.min, tzinfo=UTC)
        query = query.where(AuditLog.created_at >= max(start, cutoff))
    if date_to is not None:
        end = datetime.combine(date_to, time.max, tzinfo=UTC)
        query = query.where(AuditLog.created_at <= end)

    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if cursor is not None:
        created_at, item_id = decode_cursor(cursor)
        query = query.where(
            tuple_(AuditLog.created_at, AuditLog.id) < (created_at, item_id)
        )

    rows = (await session.execute(query.limit(limit + 1))).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        AuditEntry(
            id=entry.id,
            actor=UserSummary(id=entry.actor_user_id, name=actor_name)
            if entry.actor_user_id is not None and actor_name is not None
            else None,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            summary=_redact_text(entry.summary),
            changes=_redact_metadata(entry.changes or {}),
            created_at=entry.created_at,
        )
        for entry, actor_name in rows
    ]
    next_cursor = (
        encode_cursor(items[-1].created_at, items[-1].id)
        if has_more and items
        else None
    )
    return items, next_cursor


async def purge_expired_audit(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Delete audit rows older than 12 months under the retention exception."""
    cutoff = audit_cutoff(now)
    # The database guard compares against the database clock. Never select a
    # row it may still consider recent, so application clock skew cannot fail
    # the pass at the boundary.
    database_now = await session.scalar(select(func.now()))
    if isinstance(database_now, datetime):
        cutoff = min(cutoff, months_before(database_now, AUDIT_RETENTION_MONTHS))
    await session.execute(text("SET LOCAL leafclutch.audit_retention = 'on'"))
    try:
        deleted_ids = (
            await session.execute(
                delete(AuditLog)
                .where(AuditLog.created_at < cutoff)
                .returning(AuditLog.id)
            )
        ).scalars().all()
    except Exception:
        await session.rollback()
        raise
    await session.execute(text("SET LOCAL leafclutch.audit_retention = 'off'"))
    await session.commit()
    return len(deleted_ids)
