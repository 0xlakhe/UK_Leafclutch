"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The service in ``admin_content`` works through this seam.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Protocol, cast
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy import Text as SAText
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.models import (
    FAQ,
    FAQVersion,
    LegalPage,
    LegalPageVersion,
    Media,
    PageSection,
    PageSectionVersion,
    Product,
    ProductVersion,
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
from app.schemas.admin_content import (
    Collection,
    ContentStatus,
    FaqData,
    LegalPageData,
    PageSectionData,
    ProductData,
    ProjectData,
    ProjectMediaInput,
    ProofItemData,
    ServiceCategoryData,
    ServiceData,
    SiteSettingsData,
)
from app.schemas.content import (
    footer_links_adapter,
    proof_payload_adapter,
    section_payload_adapter,
    seo_defaults_adapter,
    working_hours_adapter,
)
from app.services.approvals import require_active_approval


class CollectionAdapter(Protocol):
    """The behaviour a collection supplies to the generic admin workflow."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    subject_attr: str | None

    def identity_key(self, identity: Any) -> str | None: ...

    def list_order(self) -> tuple[Any, ...]: ...

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select: ...

    def apply_search(self, query: Select, q: str) -> Select: ...

    def apply_category(self, query: Select, category_id: UUID) -> Select: ...

    def apply_kind(self, query: Select, kind: str) -> Select: ...

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]: ...

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any: ...

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Any,
        payload: dict[str, Any],
    ) -> None: ...

    def build_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> Any: ...

    def build_version_rows(
        self,
        identity: Any,
        version: Any,
        payload: dict[str, Any],
    ) -> list[Any]: ...

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any: ...

    async def validate_version(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> BaseModel: ...

    async def version_data(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> dict[str, Any]: ...

    async def validate_publish(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> None: ...

    async def check_unpublish(
        self, session: AsyncSession, identity: Any
    ) -> None: ...

    async def check_delete(
        self, session: AsyncSession, identity: Any
    ) -> None: ...


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _needle(value: str) -> str:
    return f"%{_escape_like(value.strip().lower())}%"


def _as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _as_uuid_or_none(value: Any) -> UUID | None:
    return None if value is None else _as_uuid(value)


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _require_data(data: Any, model: type[BaseModel], collection: str) -> None:
    if not isinstance(data, model) or getattr(data, "collection", None) != collection:
        raise APIError(
            422,
            "validation_error",
            fields={"data.collection": "The data collection must match the path."},
        )


def _invalid_stored(exc: ValidationError) -> APIError:
    return APIError(
        409,
        "invalid_state",
        message="The stored content version is invalid and cannot be published.",
    )


class BaseAdapter:
    """Defaults shared by the mutable collections and the fixed singletons."""

    name: Collection
    entity_type: str
    fixed = False
    ordered = False
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str
    subject_attr: str | None = None

    def identity_key(self, identity: Any) -> str | None:
        return None

    def list_order(self) -> tuple[Any, ...]:
        model = self.identity_model
        if self.ordered:
            return (model.published_sort_order, model.id)
        return (model.id,)

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select:
        model = self.identity_model
        if status == "in_review":
            return query.where(model.draft_state == "in_review")
        if status == "draft":
            return query.where(model.draft_state == "draft")
        if status == "published":
            return query.where(model.published_version_id.is_not(None))
        return query.where(model.published_version_id.is_(None))

    def apply_search(self, query: Select, q: str) -> Select:
        return query

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        return query

    def apply_kind(self, query: Select, kind: str) -> Select:
        return query

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]:
        raise NotImplementedError

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Any:
        raise APIError(
            422,
            "validation_error",
            message="This collection cannot create records.",
        )

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Any,
        payload: dict[str, Any],
    ) -> None:
        return None

    def build_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> Any:
        raise NotImplementedError

    def build_version_rows(
        self,
        identity: Any,
        version: Any,
        payload: dict[str, Any],
    ) -> list[Any]:
        return []

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any:
        raise APIError(409, "invalid_state")

    async def validate_version(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> BaseModel:
        raise NotImplementedError

    async def version_data(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> dict[str, Any]:
        payload = await self.validate_version(session, identity, version)
        return payload.model_dump(mode="json")

    async def validate_publish(
        self, session: AsyncSession, identity: Any, version: Any
    ) -> None:
        return None

    async def check_unpublish(
        self, session: AsyncSession, identity: Any
    ) -> None:
        return None

    async def check_delete(
        self, session: AsyncSession, identity: Any
    ) -> None:
        return None


class PageSectionAdapter(BaseAdapter):
    """The ten fixed landing sections, stored as validated JSONB payloads."""

    name: Collection = "page-sections"
    entity_type = "page_sections"
    fixed = True
    ordered = False
    identity_model = PageSection
    version_model = PageSectionVersion
    version_identity_attr = "page_section_id"

    def identity_key(self, identity: PageSection) -> str:
        return identity.section_key

    def list_order(self) -> tuple[Any, ...]:
        return (PageSection.position, PageSection.id)

    def apply_search(self, query: Select, q: str) -> Select:
        return query.where(
            func.lower(PageSection.section_key).like(_needle(q), escape="\\")
        )

    def prepare_payload(self, identity: PageSection, data: Any) -> dict[str, Any]:
        if not isinstance(data, PageSectionData):
            raise APIError(
                422,
                "validation_error",
                fields={"data.collection": "The data collection must match the path."},
            )
        if data.payload.section_key != identity.section_key:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.section_key": (
                        f"This section accepts only the "
                        f"{identity.section_key} payload."
                    )
                },
            )
        return data.model_dump(mode="json")

    def build_version(
        self,
        identity: PageSection,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> PageSectionVersion:
        return PageSectionVersion(
            page_section_id=identity.id,
            version_number=version_number,
            payload=payload["payload"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: PageSection, version: PageSectionVersion
    ) -> PageSectionData:
        try:
            payload = section_payload_adapter.validate_python(version.payload)
        except ValidationError as exc:
            raise APIError(
                409,
                "invalid_state",
                message="The stored section payload is invalid and cannot be published.",
            ) from exc
        if payload.section_key != identity.section_key:
            raise APIError(
                409,
                "invalid_state",
                message="The stored section payload does not match its section.",
            )
        return PageSectionData(collection="page-sections", payload=payload)


class ServiceAdapter(BaseAdapter):
    name: Collection = "services"
    entity_type = "services"
    ordered = True
    identity_model = Service
    version_model = ServiceVersion
    version_identity_attr = "service_id"

    def prepare_payload(self, identity: Service, data: Any) -> dict[str, Any]:
        _require_data(data, ServiceData, self.name)
        assert isinstance(data, ServiceData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Service:
        return Service(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Service,
        payload: dict[str, Any],
    ) -> None:
        category = await session.scalar(
            select(ServiceCategory).where(
                ServiceCategory.id == _as_uuid(payload["category_id"]),
                ServiceCategory.deleted_at.is_(None),
            )
        )
        if category is None:
            raise APIError(
                422,
                "validation_error",
                fields={"data.category_id": "Choose an active service category."},
            )

    def build_version(
        self,
        identity: Service,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ServiceVersion:
        return ServiceVersion(
            service_id=identity.id,
            version_number=version_number,
            service_category_id=_as_uuid(payload["category_id"]),
            icon_media_id=_as_uuid_or_none(payload.get("icon_media_id")),
            title=payload["title"],
            short_description=payload["short_description"],
            long_description=payload.get("long_description"),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: Service, version: ServiceVersion
    ) -> ServiceData:
        try:
            return ServiceData(
                collection="services",
                category_id=version.service_category_id,
                title=version.title,
                short_description=version.short_description,
                long_description=version.long_description,
                icon_media_id=version.icon_media_id,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(Service.slug).like(needle, escape="\\"),
                Service.draft_version_id.in_(
                    select(ServiceVersion.id).where(
                        func.lower(ServiceVersion.title).like(needle, escape="\\")
                    )
                ),
                Service.published_version_id.in_(
                    select(ServiceVersion.id).where(
                        func.lower(ServiceVersion.title).like(needle, escape="\\")
                    )
                ),
            )
        )

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        return query.where(
            or_(
                Service.draft_version_id.in_(
                    select(ServiceVersion.id).where(
                        ServiceVersion.service_category_id == category_id
                    )
                ),
                Service.published_version_id.in_(
                    select(ServiceVersion.id).where(
                        ServiceVersion.service_category_id == category_id
                    )
                ),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Service, version: ServiceVersion
    ) -> None:
        category = await session.scalar(
            select(ServiceCategory).where(
                ServiceCategory.id == version.service_category_id,
                ServiceCategory.deleted_at.is_(None),
            )
        )
        if category is None or category.published_version_id is None:
            raise APIError(
                409,
                "invalid_state",
                message="Publish the service category before this service.",
            )


class ServiceCategoryAdapter(BaseAdapter):
    name: Collection = "service-categories"
    entity_type = "service_categories"
    ordered = True
    identity_model = ServiceCategory
    version_model = ServiceCategoryVersion
    version_identity_attr = "service_category_id"

    def prepare_payload(
        self, identity: ServiceCategory, data: Any
    ) -> dict[str, Any]:
        _require_data(data, ServiceCategoryData, self.name)
        assert isinstance(data, ServiceCategoryData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> ServiceCategory:
        return ServiceCategory(slug=slug or "", created_by_user_id=actor_id)

    def build_version(
        self,
        identity: ServiceCategory,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ServiceCategoryVersion:
        return ServiceCategoryVersion(
            service_category_id=identity.id,
            version_number=version_number,
            name=payload["name"],
            description=payload.get("description"),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: ServiceCategory, version: ServiceCategoryVersion
    ) -> ServiceCategoryData:
        try:
            return ServiceCategoryData(
                collection="service-categories",
                name=version.name,
                description=version.description,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(ServiceCategory.slug).like(needle, escape="\\"),
                ServiceCategory.draft_version_id.in_(
                    select(ServiceCategoryVersion.id).where(
                        func.lower(ServiceCategoryVersion.name).like(
                            needle, escape="\\"
                        )
                    )
                ),
                ServiceCategory.published_version_id.in_(
                    select(ServiceCategoryVersion.id).where(
                        func.lower(ServiceCategoryVersion.name).like(
                            needle, escape="\\"
                        )
                    )
                ),
            )
        )

    async def check_unpublish(
        self, session: AsyncSession, identity: ServiceCategory
    ) -> None:
        published_service = await session.scalar(
            select(Service.id)
            .join(ServiceVersion, ServiceVersion.id == Service.published_version_id)
            .where(
                Service.published_version_id.is_not(None),
                ServiceVersion.service_category_id == identity.id,
            )
            .limit(1)
        )
        published_project = await session.scalar(
            select(Project.id)
            .join(ProjectVersion, ProjectVersion.id == Project.published_version_id)
            .where(
                Project.published_version_id.is_not(None),
                ProjectVersion.service_category_id == identity.id,
            )
            .limit(1)
        )
        if published_service is not None or published_project is not None:
            raise APIError(409, "category_in_use")

    async def check_delete(
        self, session: AsyncSession, identity: ServiceCategory
    ) -> None:
        service_version = await session.scalar(
            select(ServiceVersion.id)
            .where(ServiceVersion.service_category_id == identity.id)
            .limit(1)
        )
        project_version = await session.scalar(
            select(ProjectVersion.id)
            .where(ProjectVersion.service_category_id == identity.id)
            .limit(1)
        )
        if service_version is not None or project_version is not None:
            raise APIError(409, "category_in_use")


class FaqAdapter(BaseAdapter):
    name: Collection = "faqs"
    entity_type = "faqs"
    ordered = True
    identity_model = FAQ
    version_model = FAQVersion
    version_identity_attr = "faq_id"

    def prepare_payload(self, identity: FAQ, data: Any) -> dict[str, Any]:
        _require_data(data, FaqData, self.name)
        assert isinstance(data, FaqData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> FAQ:
        return FAQ(created_by_user_id=actor_id)

    def build_version(
        self,
        identity: FAQ,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> FAQVersion:
        return FAQVersion(
            faq_id=identity.id,
            version_number=version_number,
            question=payload["question"],
            answer=payload["answer"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: FAQ, version: FAQVersion
    ) -> FaqData:
        try:
            return FaqData(
                collection="faqs",
                question=version.question,
                answer=version.answer,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(FAQVersion.id).where(
            or_(
                func.lower(FAQVersion.question).like(needle, escape="\\"),
                func.lower(FAQVersion.answer).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                FAQ.draft_version_id.in_(matching),
                FAQ.published_version_id.in_(matching),
            )
        )


class LegalPageAdapter(BaseAdapter):
    name: Collection = "legal-pages"
    entity_type = "legal_pages"
    fixed = True
    ordered = False
    identity_model = LegalPage
    version_model = LegalPageVersion
    version_identity_attr = "legal_page_id"

    def identity_key(self, identity: LegalPage) -> str:
        return identity.page_key

    def list_order(self) -> tuple[Any, ...]:
        order = case(
            (LegalPage.page_key == "privacy", 0),
            (LegalPage.page_key == "cookies", 1),
            (LegalPage.page_key == "terms", 2),
            (LegalPage.page_key == "accessibility", 3),
            else_=4,
        )
        return (order, LegalPage.id)

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        return query.where(
            or_(
                func.lower(LegalPage.page_key).like(needle, escape="\\"),
                func.lower(LegalPage.slug).like(needle, escape="\\"),
            )
        )

    def prepare_payload(self, identity: LegalPage, data: Any) -> dict[str, Any]:
        _require_data(data, LegalPageData, self.name)
        assert isinstance(data, LegalPageData)
        return data.model_dump(mode="json")

    def build_version(
        self,
        identity: LegalPage,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> LegalPageVersion:
        return LegalPageVersion(
            legal_page_id=identity.id,
            version_number=version_number,
            title=payload["title"],
            body=payload["body"],
            effective_on=_as_date(payload["effective_on"]),
            author_id=actor_id,
            created_by_user_id=actor_id,
        )

    def build_approved_version(
        self,
        identity: LegalPage,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: LegalPageVersion,
    ) -> LegalPageVersion:
        from datetime import UTC, datetime

        return LegalPageVersion(
            legal_page_id=identity.id,
            version_number=version_number,
            title=payload["title"],
            body=payload["body"],
            effective_on=_as_date(payload["effective_on"]),
            author_id=source.author_id,
            approver_id=actor_id,
            approved_at=datetime.now(UTC),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: LegalPage, version: LegalPageVersion
    ) -> LegalPageData:
        try:
            return LegalPageData(
                collection="legal-pages",
                title=version.title,
                body=version.body,
                effective_on=version.effective_on,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    async def validate_publish(
        self, session: AsyncSession, identity: LegalPage, version: LegalPageVersion
    ) -> None:
        if (
            version.approver_id is None
            or version.approved_at is None
            or version.approver_id == version.author_id
        ):
            raise APIError(
                409,
                "approval_required",
                message=(
                    "An Admin other than the author must approve this legal "
                    "version before publication."
                ),
            )


class SiteSettingsAdapter(BaseAdapter):
    name: Collection = "site-settings"
    entity_type = "site_settings"
    fixed = True
    ordered = False
    identity_model = SiteSettings
    version_model = SiteSettingVersion
    version_identity_attr = "site_settings_id"

    def identity_key(self, identity: SiteSettings) -> str:
        return identity.settings_key

    def list_order(self) -> tuple[Any, ...]:
        return (SiteSettings.settings_key, SiteSettings.id)

    def apply_search(self, query: Select, q: str) -> Select:
        return query.where(
            func.lower(SiteSettings.settings_key).like(_needle(q), escape="\\")
        )

    def prepare_payload(self, identity: SiteSettings, data: Any) -> dict[str, Any]:
        _require_data(data, SiteSettingsData, self.name)
        assert isinstance(data, SiteSettingsData)
        return data.model_dump(mode="json")

    def build_version(
        self,
        identity: SiteSettings,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> SiteSettingVersion:
        return SiteSettingVersion(
            site_settings_id=identity.id,
            version_number=version_number,
            legal_name=payload["legal_name"],
            country_of_incorporation=payload["country_of_incorporation"],
            geographic_address=payload["geographic_address"],
            contact_email=payload["contact_email"],
            phone=payload.get("phone"),
            home_registry=payload.get("home_registry"),
            registration_number=payload.get("registration_number"),
            head_office_location=payload.get("head_office_location"),
            legal_form=payload.get("legal_form"),
            limited_liability_status=payload.get("limited_liability_status"),
            insolvency_information=payload.get("insolvency_information"),
            vat_number=payload.get("vat_number"),
            working_hours=payload.get("working_hours", []),
            footer_links=payload.get("footer_links", []),
            seo_defaults=payload.get("seo_defaults", {}),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: SiteSettings, version: SiteSettingVersion
    ) -> SiteSettingsData:
        try:
            return SiteSettingsData(
                collection="site-settings",
                legal_name=version.legal_name,
                country_of_incorporation=version.country_of_incorporation,
                geographic_address=version.geographic_address,
                contact_email=version.contact_email,
                phone=version.phone,
                home_registry=version.home_registry,
                registration_number=version.registration_number,
                head_office_location=version.head_office_location,
                legal_form=version.legal_form,
                limited_liability_status=version.limited_liability_status,
                insolvency_information=version.insolvency_information,
                vat_number=version.vat_number,
                working_hours=working_hours_adapter.validate_python(
                    version.working_hours
                ),
                footer_links=footer_links_adapter.validate_python(
                    version.footer_links
                ),
                seo_defaults=seo_defaults_adapter.validate_python(
                    version.seo_defaults
                ),
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc


async def _live_public_media_ids(
    session: AsyncSession, media_ids: set[UUID]
) -> set[UUID]:
    if not media_ids:
        return set()
    rows = (
        await session.execute(
            select(Media.id, Media.visibility, Media.deleted_at).where(
                Media.id.in_(media_ids)
            )
        )
    ).all()
    return {
        row.id
        for row in rows
        if row.visibility == "public" and row.deleted_at is None
    }


async def _require_live_public_media(
    session: AsyncSession,
    media: list[dict[str, Any]],
    *,
    field: str,
) -> None:
    media_ids = {_as_uuid(item["media_id"]) for item in media}
    if await _live_public_media_ids(session, media_ids) != media_ids:
        raise APIError(
            422,
            "validation_error",
            fields={field: "Choose live public media for this content."},
        )


class ProjectAdapter(BaseAdapter):
    name: Collection = "projects"
    entity_type = "projects"
    ordered = True
    identity_model = Project
    version_model = ProjectVersion
    version_identity_attr = "project_id"
    subject_attr: str | None = "project_version_id"

    def prepare_payload(self, identity: Project | None, data: Any) -> dict[str, Any]:
        _require_data(data, ProjectData, self.name)
        assert isinstance(data, ProjectData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Project:
        return Project(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Project | None,
        payload: dict[str, Any],
    ) -> None:
        category_id = payload.get("service_category_id")
        if category_id is not None:
            category = await session.scalar(
                select(ServiceCategory).where(
                    ServiceCategory.id == _as_uuid(category_id),
                    ServiceCategory.deleted_at.is_(None),
                )
            )
            if category is None:
                raise APIError(
                    422,
                    "validation_error",
                    fields={"data.service_category_id": "Choose an active service category."},
                )
        await _require_live_public_media(
            session, payload.get("media", []), field="data.media"
        )

    def build_version(
        self,
        identity: Project,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProjectVersion:
        return ProjectVersion(
            project_id=identity.id,
            version_number=version_number,
            service_category_id=_as_uuid_or_none(payload.get("service_category_id")),
            title=payload["title"],
            client_need=payload["client_need"],
            work_done=payload["work_done"],
            result=payload.get("result"),
            technologies=payload.get("technologies", []),
            created_by_user_id=actor_id,
        )

    def build_version_rows(
        self,
        identity: Project,
        version: ProjectVersion,
        payload: dict[str, Any],
    ) -> list[ProjectMedia]:
        rows = [
            ProjectMedia(
                project_version_id=version.id,
                media_id=_as_uuid(item["media_id"]),
                role=item["role"],
                sort_order=item["sort_order"],
            )
            for item in payload.get("media", [])
        ]
        # The media-reference trigger locks each media row; a stable order
        # keeps two concurrent project saves from deadlocking on the same pair.
        return sorted(rows, key=lambda row: str(row.media_id))

    async def validate_version(
        self, session: AsyncSession, identity: Project, version: ProjectVersion
    ) -> ProjectData:
        rows = list(
            await session.scalars(
                select(ProjectMedia)
                .where(ProjectMedia.project_version_id == version.id)
                .order_by(
                    case((ProjectMedia.role == "cover", 0), else_=1),
                    ProjectMedia.sort_order,
                    ProjectMedia.id,
                )
            )
        )
        try:
            return ProjectData(
                collection="projects",
                title=version.title,
                client_need=version.client_need,
                work_done=version.work_done,
                result=version.result,
                technologies=version.technologies,
                service_category_id=version.service_category_id,
                media=[
                    ProjectMediaInput(
                        media_id=row.media_id,
                        role=cast(Any, row.role),
                        sort_order=row.sort_order,
                    )
                    for row in rows
                ],
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProjectVersion.id).where(
            or_(
                func.lower(ProjectVersion.title).like(needle, escape="\\"),
                func.lower(ProjectVersion.client_need).like(needle, escape="\\"),
                func.lower(ProjectVersion.work_done).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                func.lower(Project.slug).like(needle, escape="\\"),
                Project.draft_version_id.in_(matching),
                Project.published_version_id.in_(matching),
            )
        )

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        matching = select(ProjectVersion.id).where(
            ProjectVersion.service_category_id == category_id
        )
        return query.where(
            or_(
                Project.draft_version_id.in_(matching),
                Project.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Project, version: ProjectVersion
    ) -> None:
        await require_active_approval(
            session, "project_version_id", version.id
        )
        if version.service_category_id is not None:
            category = await session.scalar(
                select(ServiceCategory).where(
                    ServiceCategory.id == version.service_category_id,
                    ServiceCategory.deleted_at.is_(None),
                )
            )
            if category is None or category.published_version_id is None:
                raise APIError(
                    409,
                    "invalid_state",
                    message="Publish the project category before this project.",
                )


class ProofItemAdapter(BaseAdapter):
    name: Collection = "proof-items"
    entity_type = "proof_items"
    ordered = True
    identity_model = ProofItem
    version_model = ProofItemVersion
    version_identity_attr = "proof_item_id"
    subject_attr: str | None = "proof_item_version_id"

    def prepare_payload(
        self, identity: ProofItem | None, data: Any
    ) -> dict[str, Any]:
        _require_data(data, ProofItemData, self.name)
        assert isinstance(data, ProofItemData)
        if identity is not None and data.payload.kind != identity.kind:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.kind": "The proof payload kind must match the item kind."
                },
            )
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> ProofItem:
        if kind is None:
            raise APIError(
                422,
                "validation_error",
                fields={"kind": "Choose figure, testimonial or logo."},
            )
        return ProofItem(kind=kind, created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: ProofItem | None,
        payload: dict[str, Any],
    ) -> None:
        if (
            identity is not None
            and payload["payload"]["kind"] != identity.kind
        ):
            raise APIError(
                422,
                "validation_error",
                fields={
                    "data.payload.kind": "The proof payload kind must match the item kind."
                },
            )
        media_id = payload.get("media_id")
        if media_id is not None:
            await _require_live_public_media(
                session,
                [{"media_id": media_id}],
                field="data.media_id",
            )

    def build_version(
        self,
        identity: ProofItem,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProofItemVersion:
        return ProofItemVersion(
            proof_item_id=identity.id,
            version_number=version_number,
            media_id=_as_uuid_or_none(payload.get("media_id")),
            payload=payload["payload"],
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: ProofItem, version: ProofItemVersion
    ) -> ProofItemData:
        try:
            payload = proof_payload_adapter.validate_python(version.payload)
        except ValidationError as exc:
            raise APIError(
                409,
                "invalid_state",
                message="The stored proof payload is invalid and cannot be published.",
            ) from exc
        if payload.kind != identity.kind:
            raise APIError(
                409,
                "invalid_state",
                message="The stored proof payload does not match the item kind.",
            )
        return ProofItemData(
            collection="proof-items",
            media_id=version.media_id,
            payload=payload,
        )

    def apply_kind(self, query: Select, kind: str) -> Select:
        return query.where(ProofItem.kind == kind)

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProofItemVersion.id).where(
            func.lower(sql_cast(ProofItemVersion.payload, SAText)).like(
                needle, escape="\\"
            )
        )
        return query.where(
            or_(
                ProofItem.draft_version_id.in_(matching),
                ProofItem.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self,
        session: AsyncSession,
        identity: ProofItem,
        version: ProofItemVersion,
    ) -> None:
        await require_active_approval(
            session, "proof_item_version_id", version.id
        )


class ProductAdapter(BaseAdapter):
    """Placeholder-only products behind the PRD SV-2 UK approval gate."""

    name: Collection = "products"
    entity_type = "products"
    ordered = True
    identity_model = Product
    version_model = ProductVersion
    version_identity_attr = "product_id"

    def identity_key(self, identity: Product) -> str | None:
        return identity.slug

    def prepare_payload(self, identity: Product | None, data: Any) -> dict[str, Any]:
        _require_data(data, ProductData, self.name)
        assert isinstance(data, ProductData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Product:
        return Product(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Product | None,
        payload: dict[str, Any],
    ) -> None:
        cover_media_id = payload.get("cover_media_id")
        if cover_media_id is not None:
            await _require_live_public_media(
                session,
                [{"media_id": cover_media_id}],
                field="data.cover_media_id",
            )

    def build_version(
        self,
        identity: Product,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProductVersion:
        return ProductVersion(
            product_id=identity.id,
            version_number=version_number,
            cover_media_id=_as_uuid_or_none(payload.get("cover_media_id")),
            name=payload["name"],
            summary=payload["summary"],
            description=payload.get("description"),
            approved_for_uk=False,
            created_by_user_id=actor_id,
        )

    def build_approved_version(
        self,
        identity: Product,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: ProductVersion,
    ) -> ProductVersion:
        from datetime import UTC, datetime

        return ProductVersion(
            product_id=identity.id,
            version_number=version_number,
            cover_media_id=_as_uuid_or_none(payload.get("cover_media_id")),
            name=payload["name"],
            summary=payload["summary"],
            description=payload.get("description"),
            approved_for_uk=True,
            approved_by_user_id=actor_id,
            approved_at=datetime.now(UTC),
            created_by_user_id=actor_id,
        )

    async def validate_version(
        self, session: AsyncSession, identity: Product, version: ProductVersion
    ) -> ProductData:
        try:
            return ProductData(
                collection="products",
                name=version.name,
                summary=version.summary,
                description=version.description,
                cover_media_id=version.cover_media_id,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProductVersion.id).where(
            or_(
                func.lower(ProductVersion.name).like(needle, escape="\\"),
                func.lower(ProductVersion.summary).like(needle, escape="\\"),
                func.lower(
                    func.coalesce(ProductVersion.description, "")
                ).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                func.lower(Product.slug).like(needle, escape="\\"),
                Product.draft_version_id.in_(matching),
                Product.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Product, version: ProductVersion
    ) -> None:
        if (
            not version.approved_for_uk
            or version.approved_by_user_id is None
            or version.approved_at is None
        ):
            raise APIError(
                409,
                "approval_required",
                message=(
                    "A product needs UK approval before it can be published."
                ),
            )


_ADAPTERS: dict[str, CollectionAdapter] = {}


def _register(adapter: CollectionAdapter) -> None:
    _ADAPTERS[adapter.name] = adapter


_register(PageSectionAdapter())
_register(ServiceAdapter())
_register(ServiceCategoryAdapter())
_register(ProjectAdapter())
_register(ProofItemAdapter())
_register(ProductAdapter())
_register(FaqAdapter())
_register(LegalPageAdapter())
_register(SiteSettingsAdapter())


def list_collection_adapters() -> tuple[CollectionAdapter, ...]:
    """All registered adapters in registration (registry) order."""
    return tuple(_ADAPTERS.values())


def get_collection_adapter(collection: str) -> CollectionAdapter:
    adapter = _ADAPTERS.get(collection)
    if adapter is None:
        raise APIError(404, "not_found")
    return adapter
