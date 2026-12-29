"""Projects: ordered client work with live public Media and client approval."""

from __future__ import annotations

from typing import Any, Literal, cast
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import Project, ProjectMedia, ProjectVersion
from app.features.content.collections.base import (
    BaseAdapter,
    CategoryDependency,
    CollectionRules,
    MediaReference,
    ReviewQueueSpec,
    _as_uuid_or_none,
    _invalid_stored,
    _needle,
)
from app.features.content.schemas import (
    Collection,
    ProjectData,
    ProjectMediaInput,
)


class ProjectAdapter(BaseAdapter):
    name: Collection = "projects"
    entity_type = "projects"
    fixed = False
    ordered = True
    identity_model = Project
    version_model = ProjectVersion
    version_identity_attr = "project_id"
    subject_attr: str | None = "project_version_id"
    payload_model = ProjectData
    rules = CollectionRules(
        category_dependency=CategoryDependency(
            payload_field="service_category_id",
            version_attr="service_category_id",
            field_error="data.service_category_id",
            choose_error="Choose an active service category.",
            publish_error="Publish the project category before this project.",
            required=False,
        ),
        media_references=(
            MediaReference(
                name="project_media",
                payload_path=("media",),
                many=True,
                item_field="media_id",
                live_public_on_draft=True,
                guard_table="project_media",
                reference_query=lambda media_id: select(ProjectMedia.id).where(
                    ProjectMedia.media_id == media_id
                ),
            ),
        ),
        publication_gate="client_approval",
    )
    review_queue = ReviewQueueSpec(
        title_kind="version",
        title_column="title",
        fallback_column="slug",
    )

    def build_identity(
        self, slug: str | None, actor_id: Any, kind: str | None = None
    ) -> Project:
        return Project(slug=slug or "", created_by_user_id=actor_id)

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
                media_id=UUID(str(item["media_id"])),
                role=item["role"],
                sort_order=item["sort_order"],
            )
            for item in payload.get("media", [])
        ]
        # The media-reference trigger locks each media row; a stable order
        # keeps two concurrent project saves from deadlocking on the same pair.
        return sorted(rows, key=lambda row: str(row.media_id))

    def _project_data(
        self, version: ProjectVersion, rows: list[ProjectMedia]
    ) -> ProjectData:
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
                        role=cast(Literal["cover", "screenshot"], row.role),
                        sort_order=row.sort_order,
                    )
                    for row in rows
                ],
            )
        except ValidationError as exc:
            raise _invalid_stored(exc) from exc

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
        return self._project_data(version, rows)

    async def validate_versions(
        self,
        session: AsyncSession,
        entries: list[tuple[Any, Any]],
    ) -> dict[UUID, BaseModel | APIError]:
        if not entries:
            return {}
        version_ids = sorted(version.id for _, version in entries)
        rows = list(
            await session.scalars(
                select(ProjectMedia)
                .where(ProjectMedia.project_version_id.in_(version_ids))
                .order_by(
                    case((ProjectMedia.role == "cover", 0), else_=1),
                    ProjectMedia.sort_order,
                    ProjectMedia.id,
                )
            )
        )
        media_by_version: dict[UUID, list[ProjectMedia]] = {}
        for row in rows:
            media_by_version.setdefault(row.project_version_id, []).append(row)
        results: dict[UUID, BaseModel | APIError] = {}
        for _, version in entries:
            try:
                results[version.id] = self._project_data(
                    version, media_by_version.get(version.id, [])
                )
            except APIError as exc:
                if exc.status_code != 409 or exc.code != "invalid_state":
                    raise
                results[version.id] = exc
        return results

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
