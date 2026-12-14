"""Collection registry and adapter seam for admin content.

One adapter binds a collection name to its identity/version tables and to the
rules the generic workflow needs: identity and version serialization, payload
validation, fixed/ordered behaviour and the list order. Each collection adds an
adapter without changing the router or the publish workflow.

The adapter is the only place that knows a collection's payload shape or its
identity columns. The content workflow works through this seam.
"""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import (
    Project,
    ProjectMedia,
    ProjectVersion,
    ServiceCategory,
)
from app.features.approvals.service import require_active_approval
from app.features.content.collections.base import (
    BaseAdapter,
    _as_uuid,
    _as_uuid_or_none,
    _invalid_stored,
    _needle,
    _require_data,
    _require_live_public_media,
)
from app.features.content.schemas import (
    Collection,
    ProjectData,
    ProjectMediaInput,
)


class ProjectAdapter(BaseAdapter):
    name: Collection = "projects"
    entity_type = "projects"
    ordered = True
    identity_model = Project
    version_model = ProjectVersion
    version_identity_attr = "project_id"
    subject_attr: str | None = "project_version_id"

    def prepare_payload(self, identity: Project | None, data: Any) -> dict[str, Any]:
        _require_data(data, ProjectData, self.name)
        assert isinstance(data, ProjectData)
        return data.model_dump(mode="json")

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Project:
        return Project(slug=slug or "", created_by_user_id=actor_id)

    async def validate_draft(
        self,
        session: AsyncSession,
        identity: Project | None,
        payload: dict[str, Any],
    ) -> None:
        category_id = payload.get("service_category_id")
        if category_id is not None:
            category = await session.scalar(
                select(ServiceCategory).where(
                    ServiceCategory.id == _as_uuid(category_id),
                    ServiceCategory.deleted_at.is_(None),
                )
            )
            if category is None:
                raise APIError(
                    422,
                    "validation_error",
                    fields={"data.service_category_id": "Choose an active service category."},
                )
        await _require_live_public_media(
            session, payload.get("media", []), field="data.media"
        )

    def build_version(
        self,
        identity: Project,
        version_number: int,
        payload: dict[str, Any],
        actor_id: Any,
    ) -> ProjectVersion:
        return ProjectVersion(
            project_id=identity.id,
            version_number=version_number,
            service_category_id=_as_uuid_or_none(payload.get("service_category_id")),
            title=payload["title"],
            client_need=payload["client_need"],
            work_done=payload["work_done"],
            result=payload.get("result"),
            technologies=payload.get("technologies", []),
            created_by_user_id=actor_id,
        )

    def build_version_rows(
        self,
        identity: Project,
        version: ProjectVersion,
        payload: dict[str, Any],
    ) -> list[ProjectMedia]:
        rows = [
            ProjectMedia(
                project_version_id=version.id,
                media_id=_as_uuid(item["media_id"]),
                role=item["role"],
                sort_order=item["sort_order"],
            )
            for item in payload.get("media", [])
        ]
        # The media-reference trigger locks each media row; a stable order
        # keeps two concurrent project saves from deadlocking on the same pair.
        return sorted(rows, key=lambda row: str(row.media_id))

    async def validate_version(
        self, session: AsyncSession, identity: Project, version: ProjectVersion
    ) -> ProjectData:
        rows = list(
            await session.scalars(
                select(ProjectMedia)
                .where(ProjectMedia.project_version_id == version.id)
                .order_by(
                    case((ProjectMedia.role == "cover", 0), else_=1),
                    ProjectMedia.sort_order,
                    ProjectMedia.id,
                )
            )
        )
        try:
            return ProjectData(
                collection="projects",
                title=version.title,
                client_need=version.client_need,
                work_done=version.work_done,
                result=version.result,
                technologies=version.technologies,
                service_category_id=version.service_category_id,
                media=[
                    ProjectMediaInput(
                        media_id=row.media_id,
                        role=cast(Any, row.role),
                        sort_order=row.sort_order,
                    )
                    for row in rows
                ],
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

    def apply_search(self, query: Select, q: str) -> Select:
        needle = _needle(q)
        matching = select(ProjectVersion.id).where(
            or_(
                func.lower(ProjectVersion.title).like(needle, escape="\\"),
                func.lower(ProjectVersion.client_need).like(needle, escape="\\"),
                func.lower(ProjectVersion.work_done).like(needle, escape="\\"),
            )
        )
        return query.where(
            or_(
                func.lower(Project.slug).like(needle, escape="\\"),
                Project.draft_version_id.in_(matching),
                Project.published_version_id.in_(matching),
            )
        )

    def apply_category(self, query: Select, category_id: UUID) -> Select:
        matching = select(ProjectVersion.id).where(
            ProjectVersion.service_category_id == category_id
        )
        return query.where(
            or_(
                Project.draft_version_id.in_(matching),
                Project.published_version_id.in_(matching),
            )
        )

    async def validate_publish(
        self, session: AsyncSession, identity: Project, version: ProjectVersion
    ) -> None:
        await require_active_approval(
            session, "project_version_id", version.id
        )
        if version.service_category_id is not None:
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
                    message="Publish the project category before this project.",
                )
