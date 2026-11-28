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
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.models import (
    FAQ,
    FAQVersion,
    LegalPage,
    LegalPageVersion,
    PageSection,
    PageSectionVersion,
    Project,
    ProjectVersion,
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
    ServiceCategoryData,
    ServiceData,
    SiteSettingsData,
)
from app.schemas.content import (
    SectionPayload,
    footer_links_adapter,
    section_payload_adapter,
    seo_defaults_adapter,
    working_hours_adapter,
)


class CollectionAdapter(Protocol):
    """The behaviour a collection supplies to the generic admin workflow."""

    name: Collection
    entity_type: str
    fixed: bool
    ordered: bool
    identity_model: type[Any]
    version_model: type[Any]
    version_identity_attr: str

    def identity_key(self, identity: Any) -> str | None: ...

    def list_order(self) -> tuple[Any, ...]: ...

    def apply_status(self, query: Select, status: ContentStatus | str) -> Select: ...

    def apply_search(self, query: Select, q: str) -> Select: ...

    def apply_category(self, query: Select, category_id: UUID) -> Select: ...

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]: ...

    def build_identity(self, slug: str | None, actor_id: Any) -> Any: ...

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

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any: ...

    def validate_version(self, identity: Any, version: Any) -> BaseModel: ...

    def version_data(self, identity: Any, version: Any) -> dict[str, Any]: ...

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

    def prepare_payload(self, identity: Any, data: Any) -> dict[str, Any]:
        raise NotImplementedError

    def build_identity(self, slug: str | None, actor_id: Any) -> Any:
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

    def build_approved_version(
        self,
        identity: Any,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
        source: Any,
    ) -> Any:
        raise APIError(409, "invalid_state")

    def validate_version(self, identity: Any, version: Any) -> BaseModel:
        raise NotImplementedError

    def version_data(self, identity: Any, version: Any) -> dict[str, Any]:
        raise NotImplementedError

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
        return data.payload.model_dump(mode="json")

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
            payload=payload,
            created_by_user_id=actor_id,
        )

    def validate_version(
        self, identity: PageSection, version: PageSectionVersion
    ) -> SectionPayload:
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
        return payload

    def version_data(
        self, identity: PageSection, version: PageSectionVersion
    ) -> dict[str, Any]:
        payload = self.validate_version(identity, version)
        return {
            "collection": self.name,
            "payload": payload.model_dump(mode="json"),
        }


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

    def build_identity(self, slug: str | None, actor_id: Any) -> Service:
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

    def validate_version(self, identity: Service, version: ServiceVersion) -> ServiceData:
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

    def version_data(self, identity: Service, version: ServiceVersion) -> dict[str, Any]:
        return self.validate_version(identity, version).model_dump(mode="json")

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

    def build_identity(self, slug: str | None, actor_id: Any) -> ServiceCategory:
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

    def validate_version(
        self, identity: ServiceCategory, version: ServiceCategoryVersion
    ) -> ServiceCategoryData:
        try:
            return ServiceCategoryData(
                collection="service-categories",
                name=version.name,
                description=version.description,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def version_data(
        self, identity: ServiceCategory, version: ServiceCategoryVersion
    ) -> dict[str, Any]:
        return self.validate_version(identity, version).model_dump(mode="json")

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

    def build_identity(self, slug: str | None, actor_id: Any) -> FAQ:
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

    def validate_version(self, identity: FAQ, version: FAQVersion) -> FaqData:
        try:
            return FaqData(
                collection="faqs",
                question=version.question,
                answer=version.answer,
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def version_data(self, identity: FAQ, version: FAQVersion) -> dict[str, Any]:
        return self.validate_version(identity, version).model_dump(mode="json")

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

    def validate_version(
        self, identity: LegalPage, version: LegalPageVersion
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

    def version_data(
        self, identity: LegalPage, version: LegalPageVersion
    ) -> dict[str, Any]:
        return self.validate_version(identity, version).model_dump(mode="json")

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

    def validate_version(
        self, identity: SiteSettings, version: SiteSettingVersion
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

    def version_data(
        self, identity: SiteSettings, version: SiteSettingVersion
    ) -> dict[str, Any]:
        return self.validate_version(identity, version).model_dump(mode="json")


_ADAPTERS: dict[str, CollectionAdapter] = {}


def _register(adapter: CollectionAdapter) -> None:
    _ADAPTERS[adapter.name] = adapter


_register(PageSectionAdapter())
_register(ServiceAdapter())
_register(ServiceCategoryAdapter())
_register(FaqAdapter())
_register(LegalPageAdapter())
_register(SiteSettingsAdapter())


def get_collection_adapter(collection: str) -> CollectionAdapter:
    adapter = _ADAPTERS.get(collection)
    if adapter is None:
        raise APIError(404, "not_found")
    return adapter
