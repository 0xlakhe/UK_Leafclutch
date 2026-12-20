"""The fixed Site settings singleton."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SiteSettings, SiteSettingVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CollectionRules,
    ListOrder,
    MediaReference,
    _invalid_stored,
    _needle,
)
from app.features.content.payloads import (
    footer_links_adapter,
    seo_defaults_adapter,
    working_hours_adapter,
)
from app.features.content.schemas import Collection, SiteSettingsData


class SiteSettingsAdapter(BaseAdapter):
    name: Collection = "site-settings"
    entity_type = "site_settings"
    fixed = True
    ordered = False
    identity_model = SiteSettings
    version_model = SiteSettingVersion
    version_identity_attr = "site_settings_id"
    subject_attr = None
    payload_model = SiteSettingsData
    rules = CollectionRules(
        media_references=(
            MediaReference(
                name="site_social_image",
                payload_path=("seo_defaults", "default_social_image_media_id"),
                stored_payload_path=("default_social_image_media_id",),
                guard_table="site_setting_versions",
                reference_query=lambda media_id: select(
                    SiteSettingVersion.id
                ).where(
                    SiteSettingVersion.seo_defaults[
                        "default_social_image_media_id"
                    ].astext
                    == str(media_id)
                ),
            ),
        )
    )
    review_queue = None

    def identity_key(self, identity: SiteSettings) -> str:
        return identity.settings_key

    @property
    def list_order(self) -> ListOrder:
        return ListOrder(
            name=self.name,
            expressions=(SiteSettings.settings_key,),
            value_types=(str,),
            id_column=SiteSettings.id,
            key_from_row=lambda row: (row.settings_key,),
        )

    def apply_search(self, query: Select, q: str) -> Select:
        return query.where(
            func.lower(SiteSettings.settings_key).like(_needle(q), escape="\\")
        )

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
