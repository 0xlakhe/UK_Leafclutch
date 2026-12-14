"""Response models for the public content reads.

These mirror the public schemas in ``docs/openapi.yaml``. They deliberately
contain no draft, audit, user or evidence fields: a public payload is assembled
from published versions only.
"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.features.content.payloads import (
    FooterLink,
    NonEmptyStr,
    SectionPayload,
    SEODefaults,
    WorkingHour,
)

LegalPageKey = Literal["privacy", "cookies", "terms", "accessibility"]
LEGAL_PAGE_KEYS: tuple[LegalPageKey, ...] = (
    "privacy",
    "cookies",
    "terms",
    "accessibility",
)

SectionKey = Literal[
    "hero",
    "proof_figures",
    "services",
    "not_sure",
    "featured_work",
    "how_we_work",
    "about",
    "testimonials",
    "faqs",
    "contact",
]


class PublicModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PublicSEODefaults(SEODefaults):
    """Admin SEO defaults plus the ready-to-use public social image URL.

    The URL is derived server-side from the referenced public media and only
    ever appears on public reads. ``SEODefaults`` stays the admin write model,
    so a client cannot submit or override the URL.
    """

    default_social_image_url: NonEmptyStr | None = None


class LegalLink(PublicModel):
    key: LegalPageKey
    slug: NonEmptyStr
    title: NonEmptyStr
    path: NonEmptyStr


class PrivacyNoticeRef(PublicModel):
    version_id: UUID
    version_label: NonEmptyStr
    title: NonEmptyStr
    path: NonEmptyStr


class SiteSettingsPublic(PublicModel):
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
    working_hours: list[WorkingHour]
    footer_links: list[FooterLink]
    legal_pages: list[LegalLink]
    privacy_notice: PrivacyNoticeRef | None = None
    seo_defaults: PublicSEODefaults


class MediaRef(PublicModel):
    id: UUID
    url: NonEmptyStr
    alt: NonEmptyStr
    width: int | None = None
    height: int | None = None


class PageSection(PublicModel):
    key: SectionKey
    position: int
    payload: SectionPayload


class ServiceCategoryPublic(PublicModel):
    id: UUID
    slug: NonEmptyStr
    name: NonEmptyStr
    description: NonEmptyStr | None = None


class ServicePublic(PublicModel):
    id: UUID
    slug: NonEmptyStr
    title: NonEmptyStr
    short_description: NonEmptyStr
    icon: MediaRef | None = None


class ServiceGroup(PublicModel):
    category: ServiceCategoryPublic
    items: list[ServicePublic]


class ProjectMediaPublic(PublicModel):
    role: Literal["cover", "screenshot"]
    media: MediaRef


class ProjectPublic(PublicModel):
    id: UUID
    slug: NonEmptyStr
    title: NonEmptyStr
    client_need: NonEmptyStr
    work_done: NonEmptyStr
    result: NonEmptyStr | None = None
    technologies: list[str]
    category: ServiceCategoryPublic | None = None
    media: list[ProjectMediaPublic]


class ProofFigure(PublicModel):
    id: UUID
    value: NonEmptyStr
    label: NonEmptyStr
    context: NonEmptyStr | None = None


class Testimonial(PublicModel):
    id: UUID
    quote: NonEmptyStr
    attribution_name: NonEmptyStr
    attribution_role: NonEmptyStr | None = None
    attribution_organisation: NonEmptyStr | None = None


class ClientLogo(PublicModel):
    id: UUID
    organisation_name: NonEmptyStr
    website_url: NonEmptyStr | None = None
    media: MediaRef


class FAQ(PublicModel):
    id: UUID
    question: NonEmptyStr
    answer: NonEmptyStr


class Landing(PublicModel):
    seo: PublicSEODefaults
    sections: list[PageSection]
    services: list[ServiceGroup]
    featured_projects: list[ProjectPublic]
    proof_figures: list[ProofFigure]
    testimonials: list[Testimonial]
    client_logos: list[ClientLogo]
    faqs: list[FAQ]


class LegalPage(PublicModel):
    key: LegalPageKey
    slug: NonEmptyStr
    title: NonEmptyStr
    body: NonEmptyStr
    version_number: int
    effective_on: date
    seo: PublicSEODefaults

