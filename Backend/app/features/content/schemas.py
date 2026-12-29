"""Request and response models for the admin content contract.

The collection data models are discriminated by ``collection``. Every create and
draft body carries the same discriminator, so the server can reject a payload
whose collection does not match the path. Fixed collections
(``page-sections``, ``legal-pages`` and ``site-settings``) can be drafted and
published but not created.

This module is the Pydantic source for the admin content portion of
``docs/openapi.yaml``. Endpoint routers will reuse these models so the
generated OpenAPI and this contract stay in step.
"""

from datetime import date, datetime
from typing import Annotated, Literal, TypeAlias, get_args
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.core.contracts import UserSummary
from app.features.approvals.schemas import ApprovalSummary
from app.features.content.payloads import (
    FooterLinks,
    NonEmptyStr,
    ProofPayload,
    SectionPayload,
    SEODefaults,
    WorkingHours,
)

Collection = Literal[
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
    "products",
    "site-settings",
]
COLLECTIONS: tuple[Collection, ...] = get_args(Collection)
FIXED_COLLECTIONS: frozenset[Collection] = frozenset(
    {"page-sections", "legal-pages", "site-settings"}
)
SLUG_COLLECTIONS: frozenset[Collection] = frozenset(
    {"services", "service-categories", "projects", "products"}
)

ContentStatus = Literal["draft", "in_review"]
ProofKind = Literal["figure", "testimonial", "logo"]
PublishBlockedReason = Literal[
    "no_draft",
    "already_published",
    "invalid_stored_version",
    "staff_approval_required",
    "client_approval_required",
    "client_approval_expired",
    "category_not_published",
]


class AdminContentModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PageSectionData(AdminContentModel):
    collection: Literal["page-sections"]
    payload: SectionPayload


class ServiceData(AdminContentModel):
    collection: Literal["services"]
    category_id: UUID
    title: NonEmptyStr
    short_description: NonEmptyStr
    long_description: NonEmptyStr | None = None
    icon_media_id: UUID | None = None


class ServiceCategoryData(AdminContentModel):
    collection: Literal["service-categories"]
    name: NonEmptyStr
    description: NonEmptyStr | None = None


class ProjectMediaInput(AdminContentModel):
    media_id: UUID
    role: Literal["cover", "screenshot"]
    sort_order: int = Field(default=0, ge=0)


class ProjectData(AdminContentModel):
    collection: Literal["projects"]
    title: NonEmptyStr
    client_need: NonEmptyStr
    work_done: NonEmptyStr
    result: NonEmptyStr | None = None
    technologies: list[str] = Field(default_factory=list)
    service_category_id: UUID | None = None
    media: list[ProjectMediaInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def media_order_is_unique(self) -> "ProjectData":
        seen = {(item.role, item.sort_order) for item in self.media}
        if len(seen) != len(self.media):
            raise ValueError("project media role and sort_order must be unique")
        return self


class ProofItemData(AdminContentModel):
    collection: Literal["proof-items"]
    media_id: UUID | None = None
    payload: ProofPayload


class FaqData(AdminContentModel):
    collection: Literal["faqs"]
    question: NonEmptyStr
    answer: NonEmptyStr


class LegalPageData(AdminContentModel):
    collection: Literal["legal-pages"]
    title: NonEmptyStr
    body: NonEmptyStr
    effective_on: date


class ProductData(AdminContentModel):
    collection: Literal["products"]
    name: NonEmptyStr
    summary: NonEmptyStr
    description: NonEmptyStr | None = None
    cover_media_id: UUID | None = None


class SiteSettingsData(AdminContentModel):
    collection: Literal["site-settings"]
    legal_name: NonEmptyStr
    country_of_incorporation: NonEmptyStr
    geographic_address: NonEmptyStr
    contact_email: NonEmptyStr
    phone: NonEmptyStr | None = None
    home_registry: NonEmptyStr | None = None
    registration_number: NonEmptyStr | None = None
    head_office_location: NonEmptyStr | None = None
    legal_form: NonEmptyStr | None = None
    limited_liability_status: NonEmptyStr | None = None
    insolvency_information: NonEmptyStr | None = None
    vat_number: NonEmptyStr | None = None
    working_hours: WorkingHours = Field(default_factory=lambda: WorkingHours(root=[]))
    footer_links: FooterLinks = Field(default_factory=lambda: FooterLinks(root=[]))
    seo_defaults: SEODefaults = Field(default_factory=SEODefaults)


CollectionData: TypeAlias = Annotated[
    PageSectionData
    | ServiceData
    | ServiceCategoryData
    | ProjectData
    | ProofItemData
    | FaqData
    | LegalPageData
    | ProductData
    | SiteSettingsData,
    Field(discriminator="collection"),
]
_COLLECTION_DATA_MODELS = (
    PageSectionData,
    ServiceData,
    ServiceCategoryData,
    ProjectData,
    ProofItemData,
    FaqData,
    LegalPageData,
    ProductData,
    SiteSettingsData,
)
COLLECTION_DATA_MODELS: dict[Collection, type[AdminContentModel]] = {
    get_args(model.model_fields["collection"].annotation)[0]: model
    for model in _COLLECTION_DATA_MODELS
}


class ContentVersionSummary(AdminContentModel):
    id: UUID
    version_number: int = Field(gt=0)
    created_at: datetime
    created_by: UserSummary | None = None


class ContentVersion(ContentVersionSummary):
    data: CollectionData


class StaffApproval(AdminContentModel):
    approved_by: UserSummary
    approved_at: datetime


class ContentItemSummary(AdminContentModel):
    id: UUID
    collection: Collection
    slug: NonEmptyStr | None = None
    key: NonEmptyStr | None = None
    kind: ProofKind | None = None
    draft_state: ContentStatus
    draft_version_id: UUID | None = None
    published_version_id: UUID | None = None
    approval: ApprovalSummary | None = None
    created_by: UserSummary | None = None
    updated_at: datetime
    updated_by: UserSummary | None = None
    requires_staff_approval: bool = False
    staff_approval: StaffApproval | None = None
    draft_author: UserSummary | None = None
    can_publish: bool = True
    publish_blocked_reason: PublishBlockedReason | None = None

    @model_validator(mode="after")
    def publish_readiness_is_consistent(self) -> "ContentItemSummary":
        if self.can_publish != (self.publish_blocked_reason is None):
            raise ValueError(
                "can_publish must be true exactly when publish_blocked_reason is null"
            )
        return self


class ContentItemDetail(ContentItemSummary):
    draft: ContentVersion | None = None
    published: ContentVersion | None = None


class ContentItemList(AdminContentModel):
    items: list[ContentItemSummary]
    next_cursor: str | None = None


class ContentVersionList(AdminContentModel):
    items: list[ContentVersionSummary]
    next_cursor: str | None = None


class ContentCreate(AdminContentModel):
    slug: NonEmptyStr | None = Field(default=None, max_length=160)
    key: NonEmptyStr | None = None
    kind: ProofKind | None = None
    data: CollectionData

    @model_validator(mode="after")
    def validate_identity_fields(self) -> "ContentCreate":
        collection = self.data.collection
        if collection in FIXED_COLLECTIONS:
            raise ValueError(f"{collection} records are fixed and cannot be created")
        if self.key is not None:
            raise ValueError("key is only used by fixed collections, which cannot be created")
        if collection in SLUG_COLLECTIONS:
            if self.slug is None:
                raise ValueError(f"slug is required for {collection}")
        elif self.slug is not None:
            raise ValueError(f"slug is not allowed for {collection}")

        if collection == "proof-items":
            if self.kind is None:
                raise ValueError("kind is required for proof-items")
            if not isinstance(self.data, ProofItemData):
                raise ValueError("proof-items data must be a ProofItemData")
            if self.data.payload.kind != self.kind:
                raise ValueError("proof payload kind must match the identity kind")
        elif self.kind is not None:
            raise ValueError("kind is only allowed for proof-items")
        return self


class ContentDraftUpdate(AdminContentModel):
    data: CollectionData
    expected_version_id: UUID | None = None


class PublishRequest(AdminContentModel):
    version_id: UUID | None = None


class RollbackRequest(AdminContentModel):
    version_id: UUID


class ApproveVersionRequest(AdminContentModel):
    version_id: UUID


class OrderItem(AdminContentModel):
    id: UUID
    position: int = Field(ge=0)


class OrderRequest(AdminContentModel):
    items: list[OrderItem] = Field(min_length=1)



