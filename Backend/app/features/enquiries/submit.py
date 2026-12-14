"""Public enquiry submission and anti-spam checks."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.rate_limit import RateLimiter, denied_headers, rate_limit_headers
from app.db.models import Enquiry, LegalPage, LegalPageVersion, Service, ServiceVersion
from app.features.enquiries.schemas import EnquiryCreate, EnquiryCreated
from app.features.enquiries.turnstile import TurnstileUnavailable, TurnstileVerifier
from app.features.outbox.enqueue import enqueue_enquiry_emails
from app.features.outbox.sender import OutboxConfigurationError

logger = logging.getLogger(__name__)

IP_LIMIT = 3
IP_WINDOW_SECONDS = 10 * 60
EMAIL_LIMIT = 10
EMAIL_WINDOW_SECONDS = 24 * 60 * 60
NOT_SURE_LABEL = "Not sure"

def _now() -> datetime:
    return datetime.now(UTC)


def _fallback_details() -> dict[str, str]:
    settings = get_settings()
    email = settings.enquiry_fallback_email or settings.email_reply_to
    return {"fallback_email": email} if email else {}


def _unavailable(reason: str) -> APIError:
    logger.warning(
        "enquiry dependency unavailable reason=%s",
        reason,
        extra={"event": "enquiry_dependency_unavailable", "reason": reason},
    )
    return APIError(503, "dependency_unavailable", details=_fallback_details())


@dataclass(frozen=True)
class SubmissionOutcome:
    created: EnquiryCreated
    headers: dict[str, str]


async def _published_privacy_version(session: AsyncSession) -> tuple[Any, str]:
    result = (
        await session.execute(
            select(LegalPageVersion.id, LegalPageVersion.version_number)
            .join(LegalPage, LegalPage.id == LegalPageVersion.legal_page_id)
            .where(
                LegalPage.page_key == "privacy",
                LegalPage.deleted_at.is_(None),
                LegalPage.published_version_id == LegalPageVersion.id,
                LegalPageVersion.approver_id.is_not(None),
                LegalPageVersion.approved_at.is_not(None),
            )
        )
    ).first()
    if result is None:
        raise APIError(409, "privacy_unavailable")
    version_id, version_number = result
    return version_id, f"Version {version_number}"


async def _published_service(
    session: AsyncSession, service_id: UUID
) -> tuple[Any, str] | None:
    row = (
        await session.execute(
            select(Service.id, ServiceVersion.title)
            .join(
                ServiceVersion,
                and_(
                    ServiceVersion.id == Service.published_version_id,
                    ServiceVersion.service_id == Service.id,
                ),
            )
            .where(Service.id == service_id, Service.deleted_at.is_(None))
        )
    ).first()
    if row is None:
        return None
    return row[0], row[1]


async def submit_enquiry(
    session: AsyncSession,
    payload: EnquiryCreate,
    *,
    source_ip: str,
    turnstile: TurnstileVerifier,
    limiter: RateLimiter,
) -> SubmissionOutcome:
    if payload.honeypot:
        # A filled honeypot gets the same success shape but touches nothing.
        return SubmissionOutcome(created=EnquiryCreated(), headers={})

    ip_decision = await limiter.consume(
        f"enquiry:ip:{source_ip}",
        limit=IP_LIMIT,
        window_seconds=IP_WINDOW_SECONDS,
    )
    if not ip_decision.allowed:
        raise APIError(429, "rate_limited", headers=denied_headers(ip_decision))

    try:
        verified = await turnstile.verify(payload.turnstile_token, source_ip)
    except TurnstileUnavailable as exc:
        raise _unavailable("turnstile") from exc
    if not verified:
        raise APIError(400, "turnstile_failed")

    # Per-email counting starts only after Turnstile succeeds so an attacker
    # cannot exhaust a victim's daily quota with unverified submissions.
    email_key = hashlib.sha256(
        payload.email.strip().lower().encode("utf-8")
    ).hexdigest()
    email_decision = await limiter.consume(
        f"enquiry:email:{email_key}",
        limit=EMAIL_LIMIT,
        window_seconds=EMAIL_WINDOW_SECONDS,
    )
    if not email_decision.allowed:
        raise APIError(429, "rate_limited", headers=denied_headers(email_decision))
    headers = rate_limit_headers(ip_decision, email_decision)

    try:
        version_id, version_label = await _published_privacy_version(session)
        if payload.consent_notice_version_id != version_id:
            raise APIError(
                409,
                "privacy_notice_changed",
                details={"current_version_id": str(version_id)},
            )

        service_id = payload.service_id
        service_label = NOT_SURE_LABEL
        if service_id is not None:
            service = await _published_service(session, service_id)
            if service is None:
                raise APIError(
                    422,
                    "validation_error",
                    fields={
                        "service_id": "Choose a published service, or leave it blank."
                    },
                )
            service_label = str(service[1])

        enquiry = Enquiry(
            name=payload.name,
            email=payload.email,
            company=payload.company,
            service_id=service_id,
            service_label=service_label,
            message=payload.message,
            source_page=payload.source_page,
            consent_notice_version_id=version_id,
            consent_notice_version_label=version_label,
            status="New",
        )
        session.add(enquiry)
        await session.flush()
        enqueue_enquiry_emails(session, enquiry)
        await session.commit()
    except APIError:
        raise
    except OutboxConfigurationError as exc:
        await session.rollback()
        raise _unavailable("outbox_configuration") from exc
    except SQLAlchemyError as exc:
        await session.rollback()
        raise _unavailable("database") from exc

    return SubmissionOutcome(created=EnquiryCreated(), headers=headers)
