# ADR 0008: Media storage consistency and reference locking

Status: accepted.

## Context

Phase 1 stores media objects in two Supabase Storage buckets (`site-media` for
public images, `proof-evidence` for private evidence) and records one `media`
row per object. A visibility PATCH used to move the object first and commit the
row second. A Storage failure rolled the transaction back, but a commit failure
after a successful move left the object in one bucket and the row in the other,
with no repair path. Upload completion also trusted the client's declared size
and MIME type, and the non-approval `media_in_use` checks were service-level:
a concurrent version insert could reference media between the check and the
soft delete. Approval evidence already had database triggers.

## Decision

1. **Completion verifies the object.** `complete_upload` HEADs the object and
   requires the stored size and MIME type to match the declaration. A missing
   object or a mismatch is a `422`; a mismatched object is deleted. A Storage
   error is a `503`. `checksum`, `width` and `height` stay client assertions;
   bucket `file_size_limit` and `allowed_mime_types` remain operator setup.

2. **Visibility moves are direction-aware and idempotent.** The row is locked
   `FOR UPDATE` and mutated (and flushed) before Storage is touched. The
   object is copied to the destination (an existing destination is accepted as
   a prior successful copy).
   - Private to public: copy, commit the row, delete the private source. A
     failed commit deletes the new public copy only when the row is still
     private; a lost acknowledgement is resolved from the committed row, so a
     committed declassification keeps its object.
   - Public to private: copy, delete the public source, then commit. A failed
     public delete removes the private copy; a failed commit copies the object
     back to public and removes the private copy only when the row is
     positively still public. An unknown commit outcome is never restored to
     public; the repair script resolves it from the row. No public object stays
     readable behind a private row.
   - A crash in the residual window is repaired by treating the row as
     authoritative: `scripts/reconcile_media_storage.py` removes a
     wrong-bucket copy, restores an object found only in the wrong bucket, or
     reports a missing object for backup restore.

3. **Every editorial media reference is guarded in the database.** A
   `guard_media_reference` `BEFORE INSERT` trigger takes `FOR SHARE` on the
   referenced media row and rejects a soft-deleted row for project media, proof
   versions, service icons, product covers, page-section payloads and the site
   SEO social image. Media soft deletion locks the row `FOR UPDATE` before its
   reference check. A deletion and a concurrent insert therefore serialise in
   either order. Approval evidence keeps its separate triggers.

## Consequences

- A process crash can still leave an orphan copy for the duration until the
  repair script runs; a public copy created by a private-to-public attempt
  exists during the commit that authorises the declassification.
- If a completion mismatch cannot be deleted, the request fails closed with
  `503` and an unregistered object may remain; it is not in any `media` row, so
  the row-based repair script cannot find it. Operators remove it from the
  Storage dashboard.
- Client-supplied checksum and pixel dimensions are not verified.
- The FastAPI database role needs no new grants; the triggers run as the table
  owner and the application inserts references normally.
- A long-running transaction that inserts a version reference blocks a media
  delete until it commits or rolls back; that is the intended serialisation.
