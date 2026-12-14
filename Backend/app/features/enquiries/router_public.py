"""Anonymous enquiry submission.

The request is validated, then the honeypot, rate limits, Turnstile and consent
version are checked before anything is stored. The enquiry and both outbox
rows commit together; the response never waits for an email send.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import RateLimiter
from app.db.session import get_session
from app.features.auth.dependencies import require_client_ip
from app.features.enquiries.dependencies import get_rate_limiter, get_turnstile_verifier
from app.features.enquiries.schemas import EnquiryCreate, EnquiryCreated
from app.features.enquiries.submit import submit_enquiry
from app.features.enquiries.turnstile import TurnstileVerifier

router = APIRouter(prefix="/api/v1/public", tags=["Enquiries"])


@router.post(
    "/enquiries",
    response_model=EnquiryCreated,
    status_code=status.HTTP_201_CREATED,
)
async def submit_public_enquiry(
    payload: EnquiryCreate,
    session: AsyncSession = Depends(get_session),
    turnstile: TurnstileVerifier = Depends(get_turnstile_verifier),
    limiter: RateLimiter = Depends(get_rate_limiter),
    visitor_ip: str = Depends(require_client_ip),
) -> JSONResponse:
    outcome = await submit_enquiry(
        session,
        payload,
        source_ip=visitor_ip,
        turnstile=turnstile,
        limiter=limiter,
    )
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=outcome.created.model_dump(),
        headers=outcome.headers,
    )
