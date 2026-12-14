"""Admin content routes for the page-section collection.

Editors and Admins read, save drafts and submit review. Publish, unpublish,
rollback, order and delete are Admin-only through ``require_admin``; the fixed
page-section collection refuses order and delete with ``409 invalid_state``.
Preview is the same authenticated detail read with explicit ``no-store`` and
``noindex`` headers.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import require_admin, require_staff
from app.features.content import approvals, drafting, publishing, queries
from app.features.content.collections.registry import get_collection_adapter
from app.features.content.dependencies import get_revalidator
from app.features.content.revalidation import Revalidator
from app.features.content.schemas import (
    ApproveVersionRequest,
    Collection,
    ContentCreate,
    ContentDraftUpdate,
    ContentItemDetail,
    ContentItemList,
    ContentVersion,
    ContentVersionList,
    OrderRequest,
    PublishRequest,
    RollbackRequest,
)

router = APIRouter(prefix="/api/v1/admin", tags=["Admin content"])

StatusFilter = Literal["draft", "in_review", "published", "unpublished"]
ProofKindFilter = Literal["figure", "testimonial", "logo"]


@router.get("/content/{collection}", response_model=ContentItemList)
async def list_admin_content(
    collection: Annotated[Collection, Path()],
    status_filter: Annotated[StatusFilter | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    kind: Annotated[ProofKindFilter | None, Query()] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentItemList:
    adapter = get_collection_adapter(collection)
    return await queries.list_content(
        session,
        adapter,
        status=status_filter,
        q=q,
        category_id=category_id,
        kind=kind,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "/content/{collection}",
    response_model=ContentItemDetail,
    status_code=status.HTTP_201_CREATED,
)
async def create_admin_content(
    collection: Annotated[Collection, Path()],
    payload: ContentCreate,
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await drafting.create_content(session, adapter, actor, payload)


@router.post("/content/{collection}/order", response_model=ContentItemList)
async def order_admin_content(
    collection: Annotated[Collection, Path()],
    payload: OrderRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ContentItemList:
    adapter = get_collection_adapter(collection)
    return await publishing.order_content(session, adapter, actor, payload.items)


@router.get(
    "/content/{collection}/{content_id}", response_model=ContentItemDetail
)
async def read_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await queries.get_content_detail(session, adapter, content_id)


@router.delete(
    "/content/{collection}/{content_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    adapter = get_collection_adapter(collection)
    await drafting.delete_content(session, adapter, actor, content_id)


@router.put(
    "/content/{collection}/{content_id}/draft",
    response_model=ContentVersion,
)
async def save_admin_content_draft(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    payload: ContentDraftUpdate,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentVersion:
    adapter = get_collection_adapter(collection)
    return await drafting.save_draft(
        session,
        adapter,
        actor,
        content_id,
        payload.data,
        expected_version_id=payload.expected_version_id,
        if_match=if_match,
    )


@router.post(
    "/content/{collection}/{content_id}/submit",
    response_model=ContentItemDetail,
)
async def submit_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await drafting.submit_review(session, adapter, actor, content_id)


@router.post(
    "/content/{collection}/{content_id}/publish",
    response_model=ContentItemDetail,
)
async def publish_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    payload: PublishRequest | None = None,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    revalidator: Revalidator = Depends(get_revalidator),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await publishing.publish_content(
        session,
        adapter,
        revalidator,
        actor,
        content_id,
        payload.version_id if payload is not None else None,
    )


@router.post(
    "/content/{collection}/{content_id}/unpublish",
    response_model=ContentItemDetail,
)
async def unpublish_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    revalidator: Revalidator = Depends(get_revalidator),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await publishing.unpublish_content(
        session, adapter, revalidator, actor, content_id
    )


@router.post(
    "/content/{collection}/{content_id}/rollback",
    response_model=ContentItemDetail,
)
async def rollback_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    payload: RollbackRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    revalidator: Revalidator = Depends(get_revalidator),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    return await publishing.rollback_content(
        session,
        adapter,
        revalidator,
        actor,
        content_id,
        payload.version_id,
    )


@router.post(
    "/legal-pages/{content_id}/approve",
    response_model=ContentItemDetail,
)
async def approve_legal_page(
    content_id: Annotated[UUID, Path()],
    payload: ApproveVersionRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter("legal-pages")
    return await approvals.approve_legal_version(
        session, adapter, actor, content_id, payload.version_id
    )


@router.post(
    "/products/{content_id}/approve",
    response_model=ContentItemDetail,
)
async def approve_product(
    content_id: Annotated[UUID, Path()],
    payload: ApproveVersionRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter("products")
    return await approvals.approve_product_version(
        session, adapter, actor, content_id, payload.version_id
    )


@router.get(
    "/content/{collection}/{content_id}/versions",
    response_model=ContentVersionList,
)
async def list_admin_content_versions(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentVersionList:
    adapter = get_collection_adapter(collection)
    return await queries.list_versions(
        session, adapter, content_id, cursor=cursor, limit=limit
    )


@router.get(
    "/content/{collection}/{content_id}/versions/{version_id}",
    response_model=ContentVersion,
)
async def read_admin_content_version(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    version_id: Annotated[UUID, Path()],
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentVersion:
    adapter = get_collection_adapter(collection)
    return await queries.get_content_version(
        session, adapter, content_id, version_id
    )


@router.get(
    "/preview/{collection}/{content_id}", response_model=ContentItemDetail
)
async def preview_admin_content(
    collection: Annotated[Collection, Path()],
    content_id: Annotated[UUID, Path()],
    response: Response,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ContentItemDetail:
    adapter = get_collection_adapter(collection)
    detail = await queries.get_content_detail(session, adapter, content_id)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"
    return detail
