"""The single map of editorial and approval references to a Media row.

Deletion and storage-repair preconditions read this map. Database triggers stay
the last line for concurrent inserts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Approval,
    PageSectionVersion,
    ProductVersion,
    ProjectMedia,
    ProofItemVersion,
    ServiceVersion,
    SiteSettingVersion,
)

ReferenceQuery = Callable[[UUID], Select]


@dataclass(frozen=True)
class MediaReference:
    name: str
    query: ReferenceQuery


def _approval_evidence(media_id: UUID) -> Select:
    return select(Approval.id).where(Approval.evidence_media_id == media_id)


def _project_media(media_id: UUID) -> Select:
    return select(ProjectMedia.id).where(ProjectMedia.media_id == media_id)


def _proof_item_version(media_id: UUID) -> Select:
    return select(ProofItemVersion.id).where(
        ProofItemVersion.media_id == media_id
    )


def _service_icon(media_id: UUID) -> Select:
    return select(ServiceVersion.id).where(
        ServiceVersion.icon_media_id == media_id
    )


def _product_cover(media_id: UUID) -> Select:
    return select(ProductVersion.id).where(
        ProductVersion.cover_media_id == media_id
    )


def _page_section_payload(media_id: UUID) -> Select:
    return select(PageSectionVersion.id).where(
        PageSectionVersion.payload["media_id"].astext == str(media_id)
    )


def _site_social_image(media_id: UUID) -> Select:
    return select(SiteSettingVersion.id).where(
        SiteSettingVersion.seo_defaults[
            "default_social_image_media_id"
        ].astext
        == str(media_id)
    )


MEDIA_REFERENCE_MAP: tuple[MediaReference, ...] = (
    MediaReference(name="approval_evidence", query=_approval_evidence),
    MediaReference(name="project_media", query=_project_media),
    MediaReference(name="proof_item_version", query=_proof_item_version),
    MediaReference(name="service_icon", query=_service_icon),
    MediaReference(name="product_cover", query=_product_cover),
    MediaReference(name="page_section_payload", query=_page_section_payload),
    MediaReference(name="site_social_image", query=_site_social_image),
)


async def media_is_referenced(session: AsyncSession, media_id: UUID) -> bool:
    for reference in MEDIA_REFERENCE_MAP:
        if await session.scalar(reference.query(media_id).limit(1)) is not None:
            return True
    return False


async def has_approval_evidence(session: AsyncSession, media_id: UUID) -> bool:
    return await session.scalar(_approval_evidence(media_id).limit(1)) is not None
