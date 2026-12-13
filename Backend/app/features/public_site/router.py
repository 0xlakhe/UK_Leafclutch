"""Anonymous public content reads.

Only published versions are returned. The routes add the contract cache header
and a body-derived ETag; a matching ``If-None-Match`` returns ``304``. Errors
use the shared envelope and are ``no-store``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.http_cache import public_json_response
from app.db.session import get_session
from app.features.public_site.landing import load_published_landing
from app.features.public_site.legal import load_published_legal_page
from app.features.public_site.schemas import Landing, LegalPage, SiteSettingsPublic
from app.features.public_site.site import load_published_site_settings

router = APIRouter(prefix="/api/v1/public", tags=["Public"])


@router.get(
    "/site",
    response_model=SiteSettingsPublic,
    responses={404: {"description": "No published site settings."}},
)
async def public_site(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> Response:
    settings = await load_published_site_settings(session)
    return public_json_response(request, settings)


@router.get("/landing", response_model=Landing)
async def public_landing(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> Response:
    landing = await load_published_landing(session)
    return public_json_response(request, landing)


@router.get(
    "/legal/{key}",
    response_model=LegalPage,
    responses={
        404: {"description": "Unknown key or no published, approved legal page."}
    },
)
async def public_legal_page(
    request: Request,
    key: str,
    session: AsyncSession = Depends(get_session),
) -> Response:
    page = await load_published_legal_page(session, key)
    return public_json_response(request, page)
