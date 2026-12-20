"""The registered content collection adapters and their reviewed summary specs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from app.core.errors import APIError
from app.features.content.collections.base import (
    CollectionAdapter,
    ReviewedCollection,
    ReviewTitleKind,
)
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


def get_collection_adapter(collection: str) -> CollectionAdapter:
    adapter = _ADAPTERS.get(collection)
    if adapter is None:
        raise APIError(404, "not_found")
    return adapter


def all_collection_adapters() -> tuple[CollectionAdapter, ...]:
    return tuple(_ADAPTERS.values())


@dataclass(frozen=True)
class ReviewedCollectionSpec:
    key: ReviewedCollection
    identity_model: type[Any]
    title_kind: ReviewTitleKind
    version_model: type[Any] | None = None
    title_column: str | None = None
    fallback_column: str | None = None


def reviewed_collection_specs() -> tuple[ReviewedCollectionSpec, ...]:
    specs: list[ReviewedCollectionSpec] = []
    for adapter in _ADAPTERS.values():
        review = adapter.review_queue
        if review is None:
            continue
        specs.append(
            ReviewedCollectionSpec(
                key=cast(ReviewedCollection, adapter.name),
                identity_model=adapter.identity_model,
                title_kind=review.title_kind,
                version_model=(
                    adapter.version_model
                    if review.title_kind == "version"
                    else None
                ),
                title_column=review.title_column,
                fallback_column=review.fallback_column,
            )
        )
    return tuple(specs)
