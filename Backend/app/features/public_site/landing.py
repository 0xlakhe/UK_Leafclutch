"""Assemble the published landing payload."""

from __future__ import annotations

import logging

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.content.payloads import section_payload_adapter
from app.features.public_site.loaders import (
    _load_faqs,
    _load_featured_projects,
    _load_proof_items,
    _load_public_media,
    _load_seo_defaults,
    _load_service_groups,
)
from app.features.public_site.schemas import Landing, PageSection
from app.features.public_site.sql import PUBLISHED_SECTIONS_SQL

logger = logging.getLogger(__name__)

async def load_published_landing(session: AsyncSession) -> Landing:
    rows = (await session.execute(text(PUBLISHED_SECTIONS_SQL))).mappings().all()
    sections: list[PageSection] = []
    for row in rows:
        try:
            payload = section_payload_adapter.validate_python(row["payload"])
        except ValidationError:
            logger.warning(
                "public page section skipped section_key=%s reason=invalid_payload",
                row["section_key"],
            )
            continue
        if payload.section_key != row["section_key"]:
            logger.warning(
                "public page section skipped section_key=%s reason=key_mismatch",
                row["section_key"],
            )
            continue
        sections.append(
            PageSection(
                key=row["section_key"],
                position=row["position"],
                payload=payload,
            )
        )

    figures, testimonials, logos = await _load_proof_items(session)
    section_media_ids = {
        media_id
        for section in sections
        if (media_id := getattr(section.payload, "media_id", None)) is not None
    }
    section_media = await _load_public_media(session, section_media_ids)
    for section in sections:
        media_id = getattr(section.payload, "media_id", None)
        if media_id is not None and media_id not in section_media:
            logger.warning(
                "public page section media omitted section_key=%s reason=not_public",
                section.key,
            )
            setattr(section.payload, "media_id", None)

    return Landing(
        seo=await _load_seo_defaults(session),
        sections=sections,
        services=await _load_service_groups(session),
        featured_projects=await _load_featured_projects(session),
        proof_figures=figures,
        testimonials=testimonials,
        client_logos=logos,
        faqs=await _load_faqs(session),
    )
