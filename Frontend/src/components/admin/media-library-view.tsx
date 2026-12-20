import Link from "next/link";

import { MediaUploader } from "@/components/admin/media-uploader";
import {
  AdminPageHeader,
  Badge,
  CursorPager,
  EmptyState,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import type { components } from "@/lib/api/schema";
import type { AdminFormAction } from "@/lib/admin/action-state";
import { canRole, type UserRole } from "@/lib/admin/collections";
import {
  mediaListHref,
  type MediaListQuery,
} from "@/lib/admin/filters";
import {
  formatBytes,
  formatDateTime,
  mediaVisibilityLabel,
} from "@/lib/admin/format";
import type { PresignFormAction } from "@/lib/admin/media-upload";

type Media = components["schemas"]["Media"];

export function MediaLibraryView({
  role,
  items,
  nextCursor,
  query,
  notice,
  presignAction,
  completeAction,
}: {
  role: UserRole;
  items: Media[];
  nextCursor: string | null;
  query: MediaListQuery;
  notice?: string | null;
  presignAction: PresignFormAction;
  completeAction: AdminFormAction;
}) {
  const canUpload = canRole(role, "edit");
  const backHref = query.cursor
    ? mediaListHref(query, { cursor: undefined })
    : undefined;
  const nextHref = nextCursor
    ? mediaListHref(query, { cursor: nextCursor })
    : null;

  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Media"
        title="Media library"
        description="Public site images and private approval evidence. Public images require alt text; private evidence is served through short-lived signed URLs."
        actions={
          <Badge tone={role === "Admin" ? "info" : "neutral"}>
            {role === "Admin"
              ? "Delete any upload"
              : "Upload, edit, delete own"}
          </Badge>
        }
      />

      {notice ? <Notice message={notice} /> : null}

      {canUpload ? (
        <MediaUploader
          presignAction={presignAction}
          completeAction={completeAction}
        />
      ) : null}

      <section
        aria-labelledby="media-filters-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="media-filters-heading" className="text-lg font-semibold">
          Filters
        </h2>
        <form
          method="get"
          className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <div className="space-y-1.5">
            <label htmlFor="media-q" className="block text-sm font-medium">
              Search
            </label>
            <input
              id="media-q"
              name="q"
              type="search"
              maxLength={160}
              defaultValue={query.q ?? ""}
              placeholder="File name or alt text"
              className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            />
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="media-visibility"
              className="block text-sm font-medium"
            >
              Visibility
            </label>
            <select
              id="media-visibility"
              name="visibility"
              defaultValue={query.visibility ?? ""}
              className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            >
              <option value="">Any visibility</option>
              <option value="public">Public</option>
              <option value="private">Private</option>
            </select>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
            >
              Apply filters
            </button>
            {query.q || query.visibility || query.cursor ? (
              <Link href={mediaListHref({})} className={LINK_CLASS}>
                Clear
              </Link>
            ) : null}
          </div>
        </form>
      </section>

      <section aria-labelledby="media-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="media-items-heading" className="text-lg font-semibold">
            Library
          </h2>
          <p className="text-sm text-muted">
            {items.length} {items.length === 1 ? "item" : "items"} on this page
          </p>
        </div>

        {items.length === 0 ? (
          <EmptyState>
            No media matches these filters. Upload a file above to start the
            library.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[56rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    File
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Visibility
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Size
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Alt text
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Added
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr
                    key={item.id}
                    className="border-b border-border last:border-0"
                  >
                    <td className="px-4 py-3 align-top">
                      <span className="break-all font-medium">
                        {item.original_filename}
                      </span>
                      <span className="mt-1 block font-mono text-xs text-muted">
                        {item.id}
                      </span>
                      <span className="mt-1 block text-xs text-muted">
                        {item.mime_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <Badge
                        tone={item.visibility === "public" ? "success" : "warning"}
                      >
                        {mediaVisibilityLabel(item.visibility)}
                      </Badge>
                      {item.visibility === "public" && !item.alt_text ? (
                        <span className="mt-1 block text-xs text-red-700 dark:text-red-300">
                          Alt text missing
                        </span>
                      ) : null}
                    </td>
                    <td className="px-4 py-3 align-top text-xs">
                      <span className="block">{formatBytes(item.byte_size)}</span>
                      <span className="block text-muted">
                        {item.width && item.height
                          ? `${item.width} × ${item.height}`
                          : "No dimensions"}
                      </span>
                    </td>
                    <td className="max-w-64 px-4 py-3 align-top text-xs">
                      {item.alt_text ?? (
                        <span className="text-muted">Not set</span>
                      )}
                    </td>
                    <td className="px-4 py-3 align-top text-xs text-muted">
                      <span className="block">{formatDateTime(item.created_at)}</span>
                      <span className="block">
                        {item.uploader?.name ?? "Not recorded"}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex flex-wrap gap-3">
                        <Link
                          href={`/admin/media/${item.id}`}
                          className={LINK_CLASS}
                        >
                          Open
                        </Link>
                        <Link
                          href={`/admin/media/${item.id}#preview`}
                          className={LINK_CLASS}
                        >
                          Preview
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <CursorPager backHref={backHref} nextHref={nextHref} />
      </section>

      <p className="text-sm text-muted">
        {role === "Admin"
          ? "Admins can delete any live unreferenced upload. Deleting media returns 409 media_in_use while content or an approval references it; the row stays live."
          : "Editors can upload, edit metadata and delete their own unreferenced uploads. Another user's or an unrecorded upload returns 403 forbidden; media_in_use means content or an approval still references it. FastAPI checks the role, uploader and references on every request."}
      </p>
    </main>
  );
}
