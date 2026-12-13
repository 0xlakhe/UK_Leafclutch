"""The registered content collection adapters."""

from __future__ import annotations

from app.core.errors import APIError
from app.features.content.collections.base import CollectionAdapter
from app.features.content.collections.categories import ServiceCategoryAdapter
from app.features.content.collections.faqs import FaqAdapter
from app.features.content.collections.legal_pages import LegalPageAdapter
from app.features.content.collections.pages import PageSectionAdapter
from app.features.content.collections.products import ProductAdapter
from app.features.content.collections.projects import ProjectAdapter
from app.features.content.collections.proof_items import ProofItemAdapter
from app.features.content.collections.services import ServiceAdapter
from app.features.content.collections.site_settings import SiteSettingsAdapter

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
