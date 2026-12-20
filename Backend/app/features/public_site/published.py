"""Deep published-read seam for the public site.

Owns published-version joins, the active/exact-version Approval record gate,
the approved Legal-page gate, live public Media resolution, payload hydration
and the omit-and-log policy. Page loaders are projections over this seam.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import and_, case, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.media_rules import load_live_public_media
from app.db.models import (
    FAQ as FAQModel,
)
from app.db.models import (
    Approval,
    FAQVersion,
    LegalPageVersion,
    PageSectionVersion,
    Project,
    ProjectMedia,
    ProjectVersion,
    ProofItem,
    ProofItemVersion,
    Service,
    ServiceCategory,
    ServiceCategoryVersion,
    ServiceVersion,
    SiteSettings,
    SiteSettingVersion,
)
from app.db.models import (
    LegalPage as LegalPageModel,
)
from app.db.models import (
    PageSection as PageSectionModel,
)
from app.features.approvals.policy import active_approval_condition
from app.features.content.collections.registry import get_collection_adapter
from app.features.content.payloads import (
    FooterLink,
    WorkingHour,
    footer_links_adapter,
    proof_payload_adapter,
    section_payload_adapter,
    working_hours_adapter,
)
from app.features.content.publication import legal_version_approved_condition
from app.features.public_site.helpers import _media_ref, legal_order, legal_path
from app.features.public_site.schemas import (
    FAQ,
    ClientLogo,
    LegalLink,
    LegalPage,
    MediaRef,
    PageSection,
    PrivacyNoticeRef,
    ProjectMediaPublic,
    ProjectPublic,
    ProofFigure,
    PublicSEODefaults,
    SectionKey,
    ServiceCategoryPublic,
    ServiceGroup,
    ServicePublic,
    SiteSettingsPublic,
    Testimonial,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PublishedPrivacyVersion:
    version_id: UUID
    version_number: int


def _read_path(value: Any, path: tuple[str, ...] | None) -> Any:
    if path is None:
        return None
    current = value
    for part in path:
        if isinstance(current, dict):
            if part not in current:
                return None
            current = current[part]
        else:
            if not hasattr(current, part):
                return None
            current = getattr(current, part)
    return current


async def _public_media_refs(
    session: AsyncSession, media_ids: set[UUID]
) -> dict[UUID, MediaRef]:
    rows = await load_live_public_media(session, media_ids)
    refs: dict[UUID, MediaRef] = {}
    for media in rows.values():
        ref = _media_ref(media)
        if ref is not None:
            refs[media.id] = ref
    return refs


def published_projects_query():
    active_approval = exists(
        select(Approval.id).where(
            Approval.project_version_id == ProjectVersion.id,
            active_approval_condition(),
        )
    )
    return (
        select(
            Project.id.label("project_id"),
            Project.slug,
            ProjectVersion.id.label("version_id"),
            ProjectVersion.service_category_id,
            ProjectVersion.title,
            ProjectVersion.client_need,
            ProjectVersion.work_done,
            ProjectVersion.result,
            ProjectVersion.technologies,
        )
        .join(
            ProjectVersion,
            and_(
                ProjectVersion.id == Project.published_version_id,
                ProjectVersion.project_id == Project.id,
            ),
        )
        .where(Project.deleted_at.is_(None), active_approval)
        .order_by(Project.published_sort_order, Project.id)
    )


def published_proof_items_query():
    active_approval = exists(
        select(Approval.id).where(
            Approval.proof_item_version_id == ProofItemVersion.id,
            active_approval_condition(),
        )
    )
    media_attr = get_collection_adapter("proof-items").rules.media_references[
        0
    ].version_attr
    if media_attr is None:
        raise RuntimeError("proof-items media reference needs a version attribute")
    media_column = getattr(ProofItemVersion, media_attr).label(media_attr)
    return (
        select(
            ProofItem.id.label("proof_item_id"),
            ProofItem.kind,
            ProofItemVersion.id.label("version_id"),
            media_column,
            ProofItemVersion.payload,
        )
        .join(
            ProofItemVersion,
            and_(
                ProofItemVersion.id == ProofItem.published_version_id,
                ProofItemVersion.proof_item_id == ProofItem.id,
            ),
        )
        .where(ProofItem.deleted_at.is_(None), active_approval)
        .order_by(ProofItem.published_sort_order, ProofItem.id)
    )


async def _load_published_categories(
    session: AsyncSession,
) -> list[ServiceCategoryPublic]:
    rows = (
        await session.execute(
            select(
                ServiceCategory.id,
                ServiceCategory.slug,
                ServiceCategoryVersion.name,
                ServiceCategoryVersion.description,
            )
            .join(
                ServiceCategoryVersion,
                and_(
                    ServiceCategoryVersion.id
                    == ServiceCategory.published_version_id,
                    ServiceCategoryVersion.service_category_id
                    == ServiceCategory.id,
                ),
            )
            .where(ServiceCategory.deleted_at.is_(None))
            .order_by(ServiceCategory.published_sort_order, ServiceCategory.id)
        )
    ).all()
    return [
        ServiceCategoryPublic(
            id=row.id,
            slug=row.slug,
            name=row.name,
            description=row.description,
        )
        for row in rows
    ]


async def load_published_sections(session: AsyncSession) -> list[PageSection]:
    adapter = get_collection_adapter("page-sections")
    identity_rule = adapter.rules.payload_identity[0]
    media_ref = adapter.rules.media_references[0]
    rows = (
        await session.execute(
            select(
                PageSectionModel.section_key,
                PageSectionModel.position,
                PageSectionVersion.payload,
            )
            .join(
                PageSectionVersion,
                and_(
                    PageSectionVersion.id
                    == PageSectionModel.published_version_id,
                    PageSectionVersion.page_section_id
                    == PageSectionModel.id,
                ),
            )
            .where(PageSectionModel.deleted_at.is_(None))
            .order_by(PageSectionModel.position, PageSectionModel.id)
        )
    ).all()
    sections: list[PageSection] = []
    for row in rows:
        try:
            payload = section_payload_adapter.validate_python(row.payload)
        except ValidationError:
            logger.warning(
                "public page section skipped section_key=%s reason=invalid_payload",
                row.section_key,
            )
            continue
        if (
            _read_path(payload, identity_rule.stored_payload_path)
            != getattr(row, identity_rule.identity_attr)
        ):
            logger.warning(
                "public page section skipped section_key=%s reason=key_mismatch",
                row.section_key,
            )
            continue
        sections.append(
            PageSection(
                key=cast(SectionKey, row.section_key),
                position=row.position,
                payload=payload,
            )
        )

    media_ids = {
        media_id
        for section in sections
        if (
            media_id := _read_path(
                section.payload, media_ref.stored_payload_path
            )
        )
        is not None
    }
    media = await _public_media_refs(session, media_ids)
    media_path = media_ref.stored_payload_path
    for section in sections:
        media_id = _read_path(section.payload, media_path)
        if media_id is not None and media_id not in media:
            logger.warning(
                "public page section media omitted section_key=%s reason=not_public",
                section.key,
            )
            if (
                media_path is not None
                and len(media_path) == 1
                and hasattr(section.payload, media_path[0])
            ):
                setattr(section.payload, media_path[0], None)
    return sections


async def load_published_service_groups(
    session: AsyncSession,
) -> list[ServiceGroup]:
    groups = {
        category.id: ServiceGroup(category=category, items=[])
        for category in await _load_published_categories(session)
    }
    media_attr = get_collection_adapter("services").rules.media_references[
        0
    ].version_attr
    if media_attr is None:
        raise RuntimeError("services media reference needs a version attribute")
    media_column = getattr(ServiceVersion, media_attr).label("media_id")
    service_rows = (
        await session.execute(
            select(
                Service.id,
                Service.slug,
                ServiceVersion.service_category_id,
                ServiceVersion.title,
                ServiceVersion.short_description,
                media_column,
            )
            .join(
                ServiceVersion,
                and_(
                    ServiceVersion.id == Service.published_version_id,
                    ServiceVersion.service_id == Service.id,
                ),
            )
            .where(Service.deleted_at.is_(None))
            .order_by(Service.published_sort_order, Service.id)
        )
    ).all()
    media = await _public_media_refs(
        session,
        {row.media_id for row in service_rows if row.media_id is not None},
    )
    for row in service_rows:
        group = groups.get(row.service_category_id)
        if group is None:
            continue
        group.items.append(
            ServicePublic(
                id=row.id,
                slug=row.slug,
                title=row.title,
                short_description=row.short_description,
                icon=media.get(row.media_id),
            )
        )
    return [group for group in groups.values() if group.items]


async def load_published_projects(session: AsyncSession) -> list[ProjectPublic]:
    rows = (await session.execute(published_projects_query().limit(6))).all()
    categories = {
        category.id: category
        for category in await _load_published_categories(session)
    }
    version_ids = [row.version_id for row in rows]
    media_rows = (
        (
            await session.execute(
                select(
                    ProjectMedia.project_version_id,
                    ProjectMedia.role,
                    ProjectMedia.media_id,
                )
                .where(ProjectMedia.project_version_id.in_(version_ids))
                .order_by(
                    case((ProjectMedia.role == "cover", 0), else_=1),
                    ProjectMedia.sort_order,
                    ProjectMedia.id,
                )
            )
        ).all()
        if version_ids
        else []
    )
    media = await _public_media_refs(
        session, {row.media_id for row in media_rows}
    )

    projects: list[ProjectPublic] = []
    for row in rows:
        project_media = []
        for item in media_rows:
            if item.project_version_id != row.version_id:
                continue
            ref = media.get(item.media_id)
            if ref is None:
                continue
            project_media.append(
                ProjectMediaPublic(role=item.role, media=ref)
            )
        projects.append(
            ProjectPublic(
                id=row.project_id,
                slug=row.slug,
                title=row.title,
                client_need=row.client_need,
                work_done=row.work_done,
                result=row.result,
                technologies=row.technologies,
                category=categories.get(row.service_category_id),
                media=project_media,
            )
        )
    return projects


async def load_published_proof_items(
    session: AsyncSession,
) -> tuple[list[ProofFigure], list[Testimonial], list[ClientLogo]]:
    adapter = get_collection_adapter("proof-items")
    identity_rule = adapter.rules.payload_identity[0]
    proof_media_attr = adapter.rules.media_references[0].version_attr
    if proof_media_attr is None:
        raise RuntimeError("proof-items media reference needs a version attribute")
    rows = (await session.execute(published_proof_items_query())).all()
    media = await _public_media_refs(
        session,
        {
            getattr(row, proof_media_attr)
            for row in rows
            if row.kind == "logo"
            and getattr(row, proof_media_attr) is not None
        },
    )

    figures: list[ProofFigure] = []
    testimonials: list[Testimonial] = []
    logos: list[ClientLogo] = []
    for row in rows:
        try:
            payload = proof_payload_adapter.validate_python(row.payload)
        except ValidationError:
            logger.warning(
                "public proof item skipped proof_item_id=%s reason=invalid_payload",
                row.proof_item_id,
            )
            continue
        stored_kind = _read_path(payload, identity_rule.stored_payload_path)
        if stored_kind != getattr(row, identity_rule.identity_attr):
            logger.warning(
                "public proof item skipped proof_item_id=%s reason=kind_mismatch",
                row.proof_item_id,
            )
            continue
        if payload.kind == "figure":
            figures.append(
                ProofFigure(
                    id=row.proof_item_id,
                    value=payload.value,
                    label=payload.label,
                    context=payload.context,
                )
            )
        elif payload.kind == "testimonial":
            testimonials.append(
                Testimonial(
                    id=row.proof_item_id,
                    quote=payload.quote,
                    attribution_name=payload.attribution_name,
                    attribution_role=payload.attribution_role,
                    attribution_organisation=payload.attribution_organisation,
                )
            )
        else:
            logo_media = media.get(getattr(row, proof_media_attr))
            if logo_media is None:
                logger.warning(
                    "public proof item skipped proof_item_id=%s reason=no_public_media",
                    row.proof_item_id,
                )
                continue
            logos.append(
                ClientLogo(
                    id=row.proof_item_id,
                    organisation_name=payload.organisation_name,
                    website_url=payload.website_url,
                    media=logo_media,
                )
            )
    return figures, testimonials, logos


async def load_published_faqs(session: AsyncSession) -> list[FAQ]:
    rows = (
        await session.execute(
            select(
                FAQModel.id,
                FAQVersion.question,
                FAQVersion.answer,
            )
            .join(
                FAQVersion,
                and_(
                    FAQVersion.id == FAQModel.published_version_id,
                    FAQVersion.faq_id == FAQModel.id,
                ),
            )
            .where(FAQModel.deleted_at.is_(None))
            .order_by(FAQModel.published_sort_order, FAQModel.id)
        )
    ).all()
    return [
        FAQ(id=row.id, question=row.question, answer=row.answer)
        for row in rows
    ]


async def _hydrate_seo_defaults(
    session: AsyncSession, raw: object
) -> PublicSEODefaults:
    if not isinstance(raw, dict):
        return PublicSEODefaults()
    try:
        defaults = PublicSEODefaults.model_validate(raw)
    except ValidationError:
        logger.warning("public seo defaults are invalid; using empty defaults")
        return PublicSEODefaults()
    media_path = (
        get_collection_adapter("site-settings")
        .rules.media_references[0]
        .stored_payload_path
    )
    if media_path is None or len(media_path) != 1:
        raise RuntimeError("site-settings media reference needs one stored field")
    media_field = media_path[0]
    media_id = _read_path(defaults, media_path)
    if media_id is not None:
        media = await _public_media_refs(session, {media_id})
        ref = media.get(media_id)
        if ref is None:
            logger.warning(
                "public seo default social image is not public; omitted"
            )
            setattr(defaults, media_field, None)
        elif (get_settings().supabase_url or "").strip():
            # A relative path is not a valid Open Graph URL; only emit an
            # absolute URL built from the public media reference.
            defaults.default_social_image_url = ref.url
    return defaults


async def load_published_seo_defaults(session: AsyncSession) -> PublicSEODefaults:
    raw = await session.scalar(
        select(SiteSettingVersion.seo_defaults)
        .join(
            SiteSettings,
            and_(
                SiteSettingVersion.id == SiteSettings.published_version_id,
                SiteSettingVersion.site_settings_id == SiteSettings.id,
            ),
        )
        .where(
            SiteSettings.settings_key == "site",
            SiteSettings.deleted_at.is_(None),
        )
    )
    return await _hydrate_seo_defaults(session, raw)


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


async def _load_published_legal_rows(session: AsyncSession):
    rows = (
        await session.execute(
            select(
                LegalPageModel.page_key,
                LegalPageModel.slug,
                LegalPageVersion.title,
                LegalPageVersion.version_number,
                LegalPageVersion.id.label("version_id"),
            )
            .join(
                LegalPageVersion,
                and_(
                    LegalPageVersion.id == LegalPageModel.published_version_id,
                    LegalPageVersion.legal_page_id == LegalPageModel.id,
                ),
            )
            .where(
                LegalPageModel.deleted_at.is_(None),
                legal_version_approved_condition(LegalPageVersion),
            )
        )
    ).all()
    return sorted(rows, key=lambda item: legal_order(item.page_key))


async def load_published_site_settings(
    session: AsyncSession,
) -> SiteSettingsPublic | None:
    row = (
        await session.execute(
            select(
                SiteSettingVersion.legal_name,
                SiteSettingVersion.country_of_incorporation,
                SiteSettingVersion.geographic_address,
                SiteSettingVersion.contact_email,
                SiteSettingVersion.phone,
                SiteSettingVersion.home_registry,
                SiteSettingVersion.registration_number,
                SiteSettingVersion.head_office_location,
                SiteSettingVersion.legal_form,
                SiteSettingVersion.limited_liability_status,
                SiteSettingVersion.insolvency_information,
                SiteSettingVersion.vat_number,
                SiteSettingVersion.working_hours,
                SiteSettingVersion.footer_links,
                SiteSettingVersion.seo_defaults,
            )
            .join(
                SiteSettings,
                and_(
                    SiteSettingVersion.id == SiteSettings.published_version_id,
                    SiteSettingVersion.site_settings_id == SiteSettings.id,
                ),
            )
            .where(
                SiteSettings.settings_key == "site",
                SiteSettings.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        return None

    legal_rows = await _load_published_legal_rows(session)
    legal_pages = [
        LegalLink(
            key=item.page_key,
            slug=item.slug,
            title=item.title,
            path=legal_path(item.slug),
        )
        for item in legal_rows
    ]
    privacy = next(
        (item for item in legal_rows if item.page_key == "privacy"), None
    )
    privacy_notice = (
        PrivacyNoticeRef(
            version_id=privacy.version_id,
            version_label=f"Version {privacy.version_number}",
            title=privacy.title,
            path=legal_path(privacy.slug),
        )
        if privacy is not None
        else None
    )

    return SiteSettingsPublic(
        legal_name=row.legal_name,
        country_of_incorporation=row.country_of_incorporation,
        geographic_address=row.geographic_address,
        contact_email=row.contact_email,
        phone=row.phone,
        home_registry=row.home_registry,
        registration_number=row.registration_number,
        head_office_location=row.head_office_location,
        legal_form=row.legal_form,
        limited_liability_status=row.limited_liability_status,
        insolvency_information=row.insolvency_information,
        vat_number=row.vat_number,
        working_hours=_published_hours(row.working_hours),
        footer_links=_published_footer_links(row.footer_links),
        legal_pages=legal_pages,
        privacy_notice=privacy_notice,
        seo_defaults=await _hydrate_seo_defaults(session, row.seo_defaults),
    )


async def load_privacy_notice_version(
    session: AsyncSession,
) -> PublishedPrivacyVersion | None:
    row = (
        await session.execute(
            select(
                LegalPageVersion.id,
                LegalPageVersion.version_number,
            )
            .join(
                LegalPageModel,
                and_(
                    LegalPageVersion.id == LegalPageModel.published_version_id,
                    LegalPageVersion.legal_page_id == LegalPageModel.id,
                ),
            )
            .where(
                LegalPageModel.page_key == "privacy",
                LegalPageModel.deleted_at.is_(None),
                legal_version_approved_condition(LegalPageVersion),
            )
        )
    ).first()
    if row is None:
        return None
    return PublishedPrivacyVersion(
        version_id=row.id,
        version_number=row.version_number,
    )


async def load_published_service_title(
    session: AsyncSession, service_id: UUID
) -> str | None:
    title = await session.scalar(
        select(ServiceVersion.title)
        .join(
            Service,
            and_(
                Service.published_version_id == ServiceVersion.id,
                ServiceVersion.service_id == Service.id,
            ),
        )
        .where(Service.id == service_id, Service.deleted_at.is_(None))
    )
    return title if isinstance(title, str) else None


async def load_published_legal_page(
    session: AsyncSession, key: str
) -> LegalPage | None:
    row = (
        await session.execute(
            select(
                LegalPageModel.page_key,
                LegalPageModel.slug,
                LegalPageVersion.title,
                LegalPageVersion.body,
                LegalPageVersion.version_number,
                LegalPageVersion.effective_on,
            )
            .join(
                LegalPageVersion,
                and_(
                    LegalPageVersion.id == LegalPageModel.published_version_id,
                    LegalPageVersion.legal_page_id == LegalPageModel.id,
                ),
            )
            .where(
                LegalPageModel.page_key == key,
                LegalPageModel.deleted_at.is_(None),
                legal_version_approved_condition(LegalPageVersion),
            )
        )
    ).first()
    if row is None:
        return None
    return LegalPage(
        key=row.page_key,
        slug=row.slug,
        title=row.title,
        body=row.body,
        version_number=row.version_number,
        effective_on=row.effective_on,
        seo=await load_published_seo_defaults(session),
    )
