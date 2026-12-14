"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The content workflow works through this seam.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    SiteSettings,
    SiteSettingVersion,
)
from app.features.content.collections.base import (
    BaseAdapter,
    _invalid_stored,
    _needle,
    _require_data,
)
from app.features.content.payloads import (
    footer_links_adapter,
    seo_defaults_adapter,
    working_hours_adapter,
)
from app.features.content.schemas import (
    Collection,
    SiteSettingsData,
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
