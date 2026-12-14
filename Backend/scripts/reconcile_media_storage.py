"""Reconcile media rows with Supabase Storage.

A visibility PATCH copies the object, commits the row and then removes the old
copy (or, for public-to-private, hides the public copy before the commit). A
process crash or a Storage outage in one of those steps can leave an object in
both buckets or only in the old one. This script treats the database row as
authoritative and repairs each live media row idempotently:

- object only in the expected bucket: nothing to do;
- object in both buckets: remove the unexpected copy (a leaked public copy is
  deleted for private media);
- object only in the unexpected bucket: copy it to the expected bucket, then
  remove the unexpected one;
- object in neither bucket: report it as missing; restore it from the storage
  backup and run the script again.

Run from ``Backend/`` after an interrupted visibility change:

    uv run python -m scripts.reconcile_media_storage
    uv run python -m scripts.reconcile_media_storage --media-id <uuid>

It prints media ids and outcomes only: never an object key, filename or signed
URL. Exit codes: 0 every row consistent or repaired; 1 at least one object is
missing; 2 Storage was unavailable, so the run stopped.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Media
from app.db.session import SessionLocal
from app.features.media.reconcile import (
    REPAIR_MISSING,
    REPAIR_OTHER_COPY_REMOVED,
    REPAIR_RESTORED,
    reconcile_media_object,
)
from app.features.media.storage import StorageUnavailableError, SupabaseStorageAdapter


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Repair media objects after an interrupted visibility move."
    )
    parser.add_argument(
        "--media-id",
        type=UUID,
        default=None,
        help="Repair one media row instead of every live row.",
    )
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_secret_key:
        print(
            "SUPABASE_URL and SUPABASE_SECRET_KEY must be set to repair media.",
            file=sys.stderr,
        )
        return 2
    adapter = SupabaseStorageAdapter(
        base_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key,
    )

    exit_code = 0
    async with SessionLocal() as session:
        query = select(Media).order_by(Media.created_at, Media.id)
        if args.media_id is not None:
            query = query.where(Media.id == args.media_id)
        else:
            query = query.where(Media.deleted_at.is_(None))
        for media in await session.scalars(query):
            try:
                outcome = await reconcile_media_object(adapter, settings, media)
            except StorageUnavailableError:
                print(
                    f"media {media.id}: storage unavailable; stopped. Retry later.",
                    file=sys.stderr,
                )
                return 2
            print(f"{media.id} {outcome}")
            if outcome == REPAIR_MISSING:
                exit_code = 1
            elif outcome in (REPAIR_RESTORED, REPAIR_OTHER_COPY_REMOVED):
                print(
                    f"  repaired: {outcome}; no database write was needed.",
                    file=sys.stderr,
                )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
