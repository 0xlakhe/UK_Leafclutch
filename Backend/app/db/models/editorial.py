import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.ids import uuid7
from app.db.models.common import (
    IdentityMixin,
    OrderedIdentityMixin,
    VersionMixin,
    identity_args,
    ordered_identity_args,
    version_args,
)


class PageSection(IdentityMixin, Base):
    __tablename__ = "page_sections"
    __table_args__ = identity_args(
        "page_sections", "page_section_versions", "page_section_id"
    ) + (
        Index(
            "uq_page_sections_live_key",
            "section_key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_page_sections_live_position",
            "position",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint(
            "section_key IN ('hero', 'proof_figures', 'services', 'not_sure', "
            "'featured_work', 'how_we_work', 'about', 'testimonials', 'faqs', 'contact')",
            name="ck_page_sections_section_key",
        ),
        CheckConstraint("position BETWEEN 1 AND 10", name="ck_page_sections_position"),
    )

    section_key: Mapped[str] = mapped_column(String(40), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class PageSectionVersion(VersionMixin, Base):
    __tablename__ = "page_section_versions"
    __table_args__ = version_args("page_section_versions", "page_section_id") + (
        CheckConstraint(
            "jsonb_typeof(payload) = 'object'", name="ck_page_section_versions_payload_object"
        ),
    )

    page_section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("page_sections.id", ondelete="RESTRICT"), nullable=False
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class ServiceCategory(OrderedIdentityMixin, Base):
    __tablename__ = "service_categories"
    __table_args__ = ordered_identity_args(
        "service_categories", "service_category_versions", "service_category_id"
    ) + (
        Index(
            "uq_service_categories_live_slug",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(160), nullable=False)


class ServiceCategoryVersion(VersionMixin, Base):
    __tablename__ = "service_category_versions"
    __table_args__ = version_args("service_category_versions", "service_category_id")

    service_category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class Service(OrderedIdentityMixin, Base):
    __tablename__ = "services"
    __table_args__ = ordered_identity_args(
        "services", "service_versions", "service_id"
    ) + (
        Index(
            "uq_services_live_slug",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(160), nullable=False)


class ServiceVersion(VersionMixin, Base):
    __tablename__ = "service_versions"
    __table_args__ = version_args("service_versions", "service_id") + (
        Index("ix_service_versions_category_id", "service_category_id"),
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    service_category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    icon_media_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    short_description: Mapped[str] = mapped_column(Text, nullable=False)
    long_description: Mapped[str | None] = mapped_column(Text)


class Project(OrderedIdentityMixin, Base):
    __tablename__ = "projects"
    __table_args__ = ordered_identity_args(
        "projects", "project_versions", "project_id"
    ) + (
        Index(
            "uq_projects_live_slug",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(160), nullable=False)


class ProjectVersion(VersionMixin, Base):
    __tablename__ = "project_versions"
    __table_args__ = version_args("project_versions", "project_id") + (
        Index("ix_project_versions_category_id", "service_category_id"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    service_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_categories.id", ondelete="RESTRICT"),
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    client_need: Mapped[str] = mapped_column(Text, nullable=False)
    work_done: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text)
    technologies: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]"), nullable=False
    )


class ProjectMedia(Base):
    __tablename__ = "project_media"
    __table_args__ = (
        CheckConstraint("role IN ('cover', 'screenshot')", name="ck_project_media_role"),
        CheckConstraint("sort_order >= 0", name="ck_project_media_sort_order"),
        UniqueConstraint(
            "project_version_id", "role", "sort_order", name="uq_project_media_order"
        ),
        Index("ix_project_media_media_id", "media_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    project_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_versions.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProofItem(OrderedIdentityMixin, Base):
    __tablename__ = "proof_items"
    __table_args__ = ordered_identity_args(
        "proof_items", "proof_item_versions", "proof_item_id"
    ) + (
        CheckConstraint("kind IN ('figure', 'testimonial', 'logo')", name="ck_proof_items_kind"),
    )

    kind: Mapped[str] = mapped_column(String(20), nullable=False)


class ProofItemVersion(VersionMixin, Base):
    __tablename__ = "proof_item_versions"
    __table_args__ = version_args("proof_item_versions", "proof_item_id") + (
        CheckConstraint(
            "jsonb_typeof(payload) = 'object'", name="ck_proof_item_versions_payload_object"
        ),
    )

    proof_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proof_items.id", ondelete="RESTRICT"), nullable=False
    )
    media_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media.id", ondelete="RESTRICT")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class FAQ(OrderedIdentityMixin, Base):
    __tablename__ = "faqs"
    __table_args__ = ordered_identity_args("faqs", "faq_versions", "faq_id")


class FAQVersion(VersionMixin, Base):
    __tablename__ = "faq_versions"
    __table_args__ = version_args("faq_versions", "faq_id")

    faq_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faqs.id", ondelete="RESTRICT"), nullable=False
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)


class LegalPage(IdentityMixin, Base):
    __tablename__ = "legal_pages"
    __table_args__ = identity_args(
        "legal_pages", "legal_page_versions", "legal_page_id"
    ) + (
        CheckConstraint(
            "page_key IN ('privacy', 'cookies', 'terms', 'accessibility')",
            name="ck_legal_pages_page_key",
        ),
        Index(
            "uq_legal_pages_live_key",
            "page_key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_legal_pages_live_slug",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    page_key: Mapped[str] = mapped_column(String(40), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)


class LegalPageVersion(VersionMixin, Base):
    __tablename__ = "legal_page_versions"
    __table_args__ = version_args("legal_page_versions", "legal_page_id") + (
        CheckConstraint(
            "approver_id IS NULL OR approver_id <> author_id",
            name="ck_legal_page_versions_approver_differs",
        ),
        CheckConstraint(
            "(approver_id IS NULL) = (approved_at IS NULL)",
            name="ck_legal_page_versions_approval_pair",
        ),
    )

    legal_page_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_pages.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    effective_on: Mapped[date] = mapped_column(Date, nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Product(OrderedIdentityMixin, Base):
    __tablename__ = "products"
    __table_args__ = ordered_identity_args(
        "products", "product_versions", "product_id"
    ) + (
        Index(
            "uq_products_live_slug",
            "slug",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(160), nullable=False)


class ProductVersion(VersionMixin, Base):
    __tablename__ = "product_versions"
    __table_args__ = version_args("product_versions", "product_id") + (
        CheckConstraint(
            "(approved_for_uk AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL) "
            "OR (NOT approved_for_uk AND approved_by_user_id IS NULL AND approved_at IS NULL)",
            name="ck_product_versions_uk_approval",
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media.id", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_for_uk: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SiteSettings(IdentityMixin, Base):
    __tablename__ = "site_settings"
    __table_args__ = identity_args(
        "site_settings", "site_setting_versions", "site_settings_id"
    ) + (
        CheckConstraint("settings_key = 'site'", name="ck_site_settings_singleton"),
        UniqueConstraint("settings_key", name="uq_site_settings_singleton"),
    )

    settings_key: Mapped[str] = mapped_column(String(20), default="site", server_default="site")


class SiteSettingVersion(VersionMixin, Base):
    __tablename__ = "site_setting_versions"
    __table_args__ = version_args("site_setting_versions", "site_settings_id") + (
        CheckConstraint(
            "jsonb_typeof(working_hours) = 'array' "
            "AND jsonb_typeof(footer_links) = 'array' "
            "AND jsonb_typeof(seo_defaults) = 'object'",
            name="ck_site_setting_versions_json_shapes",
        ),
    )

    site_settings_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_settings.id", ondelete="RESTRICT"), nullable=False
    )
    legal_name: Mapped[str] = mapped_column(Text, nullable=False)
    country_of_incorporation: Mapped[str] = mapped_column(Text, nullable=False)
    geographic_address: Mapped[str] = mapped_column(Text, nullable=False)
    contact_email: Mapped[str] = mapped_column(CITEXT, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text)
    home_registry: Mapped[str | None] = mapped_column(Text)
    registration_number: Mapped[str | None] = mapped_column(Text)
    head_office_location: Mapped[str | None] = mapped_column(Text)
    legal_form: Mapped[str | None] = mapped_column(Text)
    limited_liability_status: Mapped[str | None] = mapped_column(Text)
    insolvency_information: Mapped[str | None] = mapped_column(Text)
    vat_number: Mapped[str | None] = mapped_column(Text)
    working_hours: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), nullable=False
    )
    footer_links: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), nullable=False
    )
    seo_defaults: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            "(project_version_id IS NOT NULL)::integer + "
            "(proof_item_version_id IS NOT NULL)::integer = 1",
            name="ck_approvals_exclusive_arc",
        ),
        CheckConstraint(
            "expires_on IS NULL OR expires_on >= approved_on", name="ck_approvals_expiry"
        ),
        Index(
            "uq_approvals_active_project_version",
            "project_version_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND project_version_id IS NOT NULL"),
        ),
        Index(
            "uq_approvals_active_proof_item_version",
            "proof_item_version_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND proof_item_version_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    project_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_versions.id", ondelete="RESTRICT")
    )
    proof_item_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proof_item_versions.id", ondelete="RESTRICT")
    )
    evidence_media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by: Mapped[str] = mapped_column(Text, nullable=False)
    approved_on: Mapped[date] = mapped_column(Date, nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
