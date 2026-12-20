import Link from "next/link";

import { AdminActionForm } from "@/components/admin/admin-action-form";
import {
  AdminPageHeader,
  Badge,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import type { components } from "@/lib/api/schema";
import type { AdminFormAction } from "@/lib/admin/action-state";
import type { UserRole } from "@/lib/admin/collections";
import {
  formatBytes,
  formatDateTime,
  mediaVisibilityLabel,
} from "@/lib/admin/format";

type Media = components["schemas"]["Media"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

export function MediaDetailView({
  media,
  role,
  profileId,
  previewUrl,
  previewExpiresAt,
  previewError,
  notice,
  updateAction,
  deleteAction,
}: {
  media: Media;
  role: UserRole;
  profileId: string;
  previewUrl: string | null;
  previewExpiresAt: string | null;
  previewError: string | null;
  notice?: string | null;
  updateAction: AdminFormAction;
  deleteAction: AdminFormAction;
}) {
  const isImage = media.mime_type.startsWith("image/");
  const canDelete =
    role === "Admin" ||
    (role === "Editor" && media.uploader?.id === profileId);

  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Media"
        title={media.original_filename}
        description="Alt text, visibility, file name and dimensions. Changing visibility moves the stored object between the public and private buckets."
        actions={
          <>
            <Link href="/admin/media" className={LINK_CLASS}>
              Back to media
            </Link>
            <Badge
              tone={media.visibility === "public" ? "success" : "warning"}
            >
              {mediaVisibilityLabel(media.visibility)}
            </Badge>
            {media.deleted_at ? <Badge tone="danger">Soft-deleted</Badge> : null}
          </>
        }
      />

      {notice ? <Notice message={notice} /> : null}

      {media.deleted_at ? (
        <Notice
          tone="warning"
          message={`This media was soft-deleted on ${formatDateTime(media.deleted_at)}. It stays out of every picker.`}
        />
      ) : null}

      <section
        id="preview"
        aria-labelledby="media-preview-heading"
        className="space-y-3 rounded-xl border border-border bg-card p-4"
      >
        <h2 id="media-preview-heading" className="text-lg font-semibold">
          Preview
        </h2>
        <p className="text-sm text-muted">
          {media.visibility === "public"
            ? "Public media is served from its public URL."
            : `Private evidence is served by a signed URL that expires after five minutes${
                previewExpiresAt
                  ? ` (this link expires ${formatDateTime(previewExpiresAt)})`
                  : ""
              }.`}
        </p>

        {previewError ? (
          <p
            role="alert"
            className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
          >
            {previewError}
          </p>
        ) : null}

        {previewUrl && isImage ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={previewUrl}
            alt={media.alt_text ?? ""}
            className="max-h-96 w-auto max-w-full rounded-md border border-border"
          />
        ) : null}

        {previewUrl && !isImage ? (
          <p className="text-sm">
            <a
              href={previewUrl}
              target="_blank"
              rel="noreferrer noopener"
              className={LINK_CLASS}
            >
              Open private evidence in a new tab
            </a>
          </p>
        ) : null}

        {!previewUrl && !previewError ? (
          <p className="text-sm text-muted">
            A preview link is not available right now. Reload the page to request
            a fresh signed URL.
          </p>
        ) : null}
      </section>

      <section
        aria-labelledby="media-metadata-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="media-metadata-heading" className="text-lg font-semibold">
          Stored metadata
        </h2>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-3">
          <div>
            <dt className="font-medium text-muted">Media id</dt>
            <dd className="mt-1 font-mono break-all">{media.id}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Bucket</dt>
            <dd className="mt-1 font-mono break-all">{media.bucket}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Object key</dt>
            <dd className="mt-1 font-mono break-all">{media.object_key}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Content type</dt>
            <dd className="mt-1">{media.mime_type}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Size</dt>
            <dd className="mt-1">{formatBytes(media.byte_size)}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Dimensions</dt>
            <dd className="mt-1">
              {media.width && media.height
                ? `${media.width} × ${media.height}`
                : "Not recorded"}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Checksum</dt>
            <dd className="mt-1 font-mono text-xs break-all">
              {media.checksum}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Uploaded by</dt>
            <dd className="mt-1">{media.uploader?.name ?? "Not recorded"}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Uploaded</dt>
            <dd className="mt-1">{formatDateTime(media.created_at)}</dd>
          </div>
        </dl>
      </section>

      {!media.deleted_at ? (
        <section
          aria-labelledby="media-edit-heading"
          className="rounded-xl border border-border bg-card p-4"
        >
          <h2 id="media-edit-heading" className="text-lg font-semibold">
            Edit metadata
          </h2>
          <p className="mt-1 text-sm text-muted">
            A public image must keep non-blank alt text. Private media used as
            approval evidence cannot become public.
          </p>
          <AdminActionForm
            action={updateAction}
            submitLabel="Save metadata"
            pendingLabel="Saving metadata…"
            className="mt-4 grid gap-4 sm:grid-cols-2"
          >
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="media-alt" className={LABEL_CLASS}>
                Alt text
              </label>
              <textarea
                id="media-alt"
                name="alt_text"
                rows={3}
                maxLength={1000}
                defaultValue={media.alt_text ?? ""}
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="media-filename" className={LABEL_CLASS}>
                File name
              </label>
              <input
                id="media-filename"
                name="original_filename"
                required
                maxLength={255}
                defaultValue={media.original_filename}
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="media-visibility-edit" className={LABEL_CLASS}>
                Visibility
              </label>
              <select
                id="media-visibility-edit"
                name="visibility"
                defaultValue={media.visibility}
                className={INPUT_CLASS}
              >
                <option value="public">Public</option>
                <option value="private">Private</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="media-width" className={LABEL_CLASS}>
                Width (px)
              </label>
              <input
                id="media-width"
                name="width"
                type="number"
                min={1}
                step={1}
                defaultValue={media.width ?? ""}
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="media-height" className={LABEL_CLASS}>
                Height (px)
              </label>
              <input
                id="media-height"
                name="height"
                type="number"
                min={1}
                step={1}
                defaultValue={media.height ?? ""}
                className={INPUT_CLASS}
              />
            </div>
          </AdminActionForm>
        </section>
      ) : null}

      <section
        aria-labelledby="media-delete-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="media-delete-heading" className="text-lg font-semibold">
          Delete
        </h2>
        {canDelete ? (
          <>
            <p className="mt-1 text-sm text-muted">
              A soft delete hides the media everywhere and leaves the stored
              object untouched. Content, a page section, a product cover, a
              service icon or an approval that references it returns{" "}
              <span className="font-mono text-xs">409 media_in_use</span>.
              FastAPI checks the role, uploader and references on every request.
            </p>
            <AdminActionForm
              action={deleteAction}
              submitLabel="Delete media"
              pendingLabel="Deleting…"
              className="mt-4"
            >
              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  name="confirm"
                  value="yes"
                  required
                  className="mt-1 size-4"
                />
                <span>
                  I understand this soft deletes the media record and removes it
                  from pickers.
                </span>
              </label>
            </AdminActionForm>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted">
            {media.uploader
              ? "Only the uploader or an Admin can delete this media."
              : "This media has no recorded uploader, so only an Admin can delete it."}{" "}
            Ask an Admin if this file is no longer needed; a 409 media_in_use
            means content still references it. FastAPI checks the role, uploader
            and references on every request.
          </p>
        )}
      </section>
    </main>
  );
}
