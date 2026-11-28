from typing import Annotated, Literal, TypeAlias
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TimeString = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]


class PayloadModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ActionLink(PayloadModel):
    label: NonEmptyStr
    href: NonEmptyStr


class WorkStage(PayloadModel):
    title: NonEmptyStr
    body: NonEmptyStr


class HeroSectionPayload(PayloadModel):
    section_key: Literal["hero"]
    headline: NonEmptyStr
    introduction: NonEmptyStr | None = None
    primary_action: ActionLink | None = None
    secondary_action: ActionLink | None = None
    media_id: UUID | None = None


class ProofFiguresSectionPayload(PayloadModel):
    section_key: Literal["proof_figures"]
    heading: NonEmptyStr | None = None


class ServicesSectionPayload(PayloadModel):
    section_key: Literal["services"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None


class NotSureSectionPayload(PayloadModel):
    section_key: Literal["not_sure"]
    heading: NonEmptyStr
    body: NonEmptyStr
    action: ActionLink | None = None


class FeaturedWorkSectionPayload(PayloadModel):
    section_key: Literal["featured_work"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None


class HowWeWorkSectionPayload(PayloadModel):
    section_key: Literal["how_we_work"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None
    stages: list[WorkStage] = Field(default_factory=list, max_length=4)
    code_ownership_note: NonEmptyStr | None = None
    security_note: NonEmptyStr | None = None
    uk_hours_note: NonEmptyStr | None = None


class AboutSectionPayload(PayloadModel):
    section_key: Literal["about"]
    heading: NonEmptyStr | None = None
    body: NonEmptyStr
    media_id: UUID | None = None


class TestimonialsSectionPayload(PayloadModel):
    section_key: Literal["testimonials"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None


class FAQsSectionPayload(PayloadModel):
    section_key: Literal["faqs"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None


class ContactSectionPayload(PayloadModel):
    section_key: Literal["contact"]
    heading: NonEmptyStr | None = None
    introduction: NonEmptyStr | None = None
    response_time_text: NonEmptyStr | None = None
    what_happens_next: NonEmptyStr | None = None
    calendar_link: ActionLink | None = None


SectionPayload: TypeAlias = Annotated[
    HeroSectionPayload
    | ProofFiguresSectionPayload
    | ServicesSectionPayload
    | NotSureSectionPayload
    | FeaturedWorkSectionPayload
    | HowWeWorkSectionPayload
    | AboutSectionPayload
    | TestimonialsSectionPayload
    | FAQsSectionPayload
    | ContactSectionPayload,
    Field(discriminator="section_key"),
]
section_payload_adapter = TypeAdapter(SectionPayload)


class FigureProofPayload(PayloadModel):
    kind: Literal["figure"]
    value: NonEmptyStr
    label: NonEmptyStr
    context: NonEmptyStr | None = None


class TestimonialProofPayload(PayloadModel):
    kind: Literal["testimonial"]
    quote: NonEmptyStr
    attribution_name: NonEmptyStr
    attribution_role: NonEmptyStr | None = None
    attribution_organisation: NonEmptyStr | None = None


class LogoProofPayload(PayloadModel):
    kind: Literal["logo"]
    organisation_name: NonEmptyStr
    website_url: NonEmptyStr | None = None


ProofPayload: TypeAlias = Annotated[
    FigureProofPayload | TestimonialProofPayload | LogoProofPayload,
    Field(discriminator="kind"),
]
proof_payload_adapter = TypeAdapter(ProofPayload)


class WorkingHour(PayloadModel):
    day: Literal[
        "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
    ]
    closed: bool
    opens: TimeString | None = None
    closes: TimeString | None = None

    @model_validator(mode="after")
    def validate_hours(self) -> "WorkingHour":
        if self.closed and (self.opens is not None or self.closes is not None):
            raise ValueError("closed days cannot have opening times")
        if not self.closed and (self.opens is None or self.closes is None):
            raise ValueError("open days require opening and closing times")
        return self


class WorkingHours(RootModel[list[WorkingHour]]):
    @model_validator(mode="after")
    def validate_unique_days(self) -> "WorkingHours":
        days = [entry.day for entry in self.root]
        if len(days) != len(set(days)):
            raise ValueError("each day may appear only once")
        return self


class FooterLink(PayloadModel):
    label: NonEmptyStr
    href: NonEmptyStr


class FooterLinks(RootModel[list[FooterLink]]):
    pass


class SEODefaults(PayloadModel):
    meta_title: NonEmptyStr | None = None
    meta_description: NonEmptyStr | None = None
    default_social_image_media_id: UUID | None = None


working_hours_adapter = TypeAdapter(WorkingHours)
footer_links_adapter = TypeAdapter(FooterLinks)
seo_defaults_adapter = TypeAdapter(SEODefaults)
