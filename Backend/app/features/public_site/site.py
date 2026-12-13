"""Published site settings and legal links."""

from __future__ import annotations

import logging

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.features.content.payloads import (
    FooterLink,
    WorkingHour,
    footer_links_adapter,
    working_hours_adapter,
)
from app.features.public_site.legal import _legal_order, legal_path
from app.features.public_site.loaders import _load_seo_defaults
from app.features.public_site.schemas import (
    LegalLink,
    PrivacyNoticeRef,
    SiteSettingsPublic,
)
from app.features.public_site.sql import (
    PUBLISHED_LEGAL_LINKS_SQL,
    PUBLISHED_SITE_SETTINGS_SQL,
)

logger = logging.getLogger(__name__)

def _published_hours(value: object) -> list[WorkingHour]:
    try:
        return working_hours_adapter.validate_python(value).root
    except ValidationError:
        logger.warning(
            "published site settings field is invalid field=working_hours"
        )
        return []


def _published_footer_links(value: object) -> list[FooterLink]:
    try:
        return footer_links_adapter.validate_python(value).root
    except ValidationError:
        logger.warning(
            "published site settings field is invalid field=footer_links"
        )
        return []


async def load_published_site_settings(session: AsyncSession) -> SiteSettingsPublic:
    row = (await session.execute(text(PUBLISHED_SITE_SETTINGS_SQL))).mappings().first()
    if row is None:
        raise APIError(404, "not_found")

    legal_rows = (
        (await session.execute(text(PUBLISHED_LEGAL_LINKS_SQL))).mappings().all()
    )
    legal_rows = sorted(legal_rows, key=lambda item: _legal_order(item["page_key"]))

    legal_pages = [
        LegalLink(
            key=item["page_key"],
            slug=item["slug"],
            title=item["title"],
            path=legal_path(item["slug"]),
        )
        for item in legal_rows
    ]
    privacy = next(
        (item for item in legal_rows if item["page_key"] == "privacy"), None
    )
    privacy_notice = (
        PrivacyNoticeRef(
            version_id=privacy["version_id"],
            version_label=f"Version {privacy['version_number']}",
            title=privacy["title"],
            path=legal_path(privacy["slug"]),
        )
        if privacy is not None
        else None
    )

    return SiteSettingsPublic(
        legal_name=row["legal_name"],
        country_of_incorporation=row["country_of_incorporation"],
        geographic_address=row["geographic_address"],
        contact_email=row["contact_email"],
        phone=row["phone"],
        home_registry=row["home_registry"],
        registration_number=row["registration_number"],
        head_office_location=row["head_office_location"],
        legal_form=row["legal_form"],
        limited_liability_status=row["limited_liability_status"],
        insolvency_information=row["insolvency_information"],
        vat_number=row["vat_number"],
        working_hours=_published_hours(row["working_hours"]),
        footer_links=_published_footer_links(row["footer_links"]),
        legal_pages=legal_pages,
        privacy_notice=privacy_notice,
        seo_defaults=await _load_seo_defaults(session),
    )
