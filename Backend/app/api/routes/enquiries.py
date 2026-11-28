"""Anonymous enquiry submission.

The request is validated, then the honeypot, rate limits, Turnstile and consent
version are checked before anything is stored. The enquiry and both outbox
rows commit together; the response never waits for an email send.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_rate_limiter, get_turnstile_verifier
from app.core.rate_limit import RateLimiter
from app.db.session import get_session
from app.schemas.enquiries import EnquiryCreate, EnquiryCreated
from app.services.enquiries import submit_enquiry
from app.services.turnstile import TurnstileVerifier

router = APIRouter(prefix="/api/v1/public", tags=["Enquiries"])


def client_ip(request: Request) -> str:
    """The visitor IP for rate limiting only; it is never stored or logged.

    Cloudflare sets ``CF-Connecting-IP`` at the edge. Without it, the socket
    peer is used. A forged header is no worse than the socket peer for an
    in-process limiter and the production edge limit is the real boundary.
    """
    forwarded = (request.headers.get("cf-connecting-ip") or "").strip()
    if forwarded and len(forwarded) <= 64:
        return forwarded
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


@router.post(
    "/enquiries",
    response_model=EnquiryCreated,
    status_code=status.HTTP_201_CREATED,
)
async def submit_public_enquiry(
    payload: EnquiryCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
    turnstile: TurnstileVerifier = Depends(get_turnstile_verifier),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> JSONResponse:
    outcome = await submit_enquiry(
        session,
        payload,
        source_ip=client_ip(request),
        turnstile=turnstile,
        limiter=limiter,
    )
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=outcome.created.model_dump(),
        headers=outcome.headers,
    )
