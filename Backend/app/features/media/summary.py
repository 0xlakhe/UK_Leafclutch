"""Media counts for the Admin dashboard."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Media


class DashboardMedia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    private: int = Field(ge=0)


async def get_media_summary(session: AsyncSession) -> DashboardMedia:
    row = (
        await session.execute(
            select(
                func.count(Media.id).label("total"),
                func.count(Media.id)
                .filter(Media.visibility == "private")
                .label("private"),
            ).where(Media.deleted_at.is_(None))
        )
    ).one()
    return DashboardMedia(
        total=int(row.total),
        private=int(row.private),
    )
