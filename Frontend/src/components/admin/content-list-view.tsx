import Link from "next/link";

import { AdminActionForm } from "@/components/admin/admin-action-form";
import { CreateContentForm } from "@/components/admin/create-content-form";
import {
  CONTENT_FILTER_STATUSES,
  PROOF_KINDS,
  approvalLabel,
  canRole,
  collectionMeta,
  identityLabel,
  statusLabel,
  type Collection,
  type ContentItemSummary,
  type ContentOrderOption,
  type UserRole,
} from "@/lib/admin/collections";
import type {
  AdminFormAction,
  AdminIssue,
} from "@/lib/admin/action-state";
import {
  contentListHref,
  firstPageHref,
  hasFilters,
  nextPageHref,
  type ContentListQuery,
} from "@/lib/admin/query";

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4";

const BADGE_BASE =
  "inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium";

function Badge({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "published" | "review" | "warning" | "danger";
}) {
  const classes =
    tone === "published"
      ? "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
      : tone === "review"
        ? "border-blue-300 bg-blue-50 text-blue-900 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-100"
        : tone === "warning"
          ? "border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          : tone === "danger"
            ? "border-red-300 bg-red-50 text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
            : "border-border bg-background text-foreground";

  return <span className={`${BADGE_BASE} ${classes}`}>{children}</span>;
}

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Not recorded"
    : dateFormatter.format(date);
}

export function ContentListView({
  collection,
  role,
  items,
  nextCursor,
  query,
  categoryOptions = [],
  orderItems,
  orderIssue,
  createAction,
  reorderAction,
  notice,
}: {
  collection: Collection;
  role: UserRole;
  items: ContentItemSummary[];
  nextCursor: string | null;
  query: ContentListQuery;
  categoryOptions?: { id: string; label: string }[];
  orderItems?: ContentOrderOption[] | null;
  orderIssue?: AdminIssue | null;
  createAction: AdminFormAction;
  reorderAction: AdminFormAction;
  notice?: string | null;
}) {
  const meta = collectionMeta(collection);
  const canCreate = !meta.fixed && canRole(role, "create");
  const canOrder = !meta.fixed && meta.ordered && canRole(role, "order");
  const showOrder =
    canOrder && orderItems && orderItems.length > 0 && !orderIssue;
  const clearHref = contentListHref(collection, {});
  const rowLabel = (item: ContentItemSummary) =>
    collection === "faqs"
      ? `FAQ ${item.id.slice(0, 8)}…`
      : identityLabel(item);

  return (
    <main className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
            Content
          </p>
          <h1 className="text-3xl font-semibold tracking-tight">{meta.label}</h1>
          <p className="max-w-3xl text-sm text-muted">{meta.description}</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link href="/admin/content" className={LINK_CLASS}>
            All collections
          </Link>
          {meta.fixed ? (
            <Badge tone="warning">Fixed collection</Badge>
          ) : (
            <Badge tone="published">
              {meta.ordered ? "Ordered collection" : "Mutable collection"}
            </Badge>
          )}
        </div>
      </header>

      {notice ? (
        <p
          role="status"
          className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
        >
          {notice}
        </p>
      ) : null}

      {meta.fixed ? (
        <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
          {meta.fixedReason}
        </p>
      ) : null}

      <section
        aria-labelledby="content-filters-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="content-filters-heading" className="text-lg font-semibold">
          Filters
        </h2>
        <form method="get" className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1.5">
            <label htmlFor="filter-status" className="block text-sm font-medium">
              Status
            </label>
            <select
              id="filter-status"
              name="status"
              defaultValue={query.status ?? ""}
              className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            >
              <option value="">Any status</option>
              {CONTENT_FILTER_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status === "in_review" ? "In review" : status}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="filter-q" className="block text-sm font-medium">
              Search
            </label>
            <input
              id="filter-q"
              name="q"
              type="search"
              maxLength={160}
              defaultValue={query.q ?? ""}
              placeholder="Key, slug or title"
              className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            />
          </div>

          {meta.categoryField ? (
            <div className="space-y-1.5">
              <label
                htmlFor="filter-category"
                className="block text-sm font-medium"
              >
                Service category
              </label>
              <select
                id="filter-category"
                name="category_id"
                defaultValue={query.categoryId ?? ""}
                className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              >
                <option value="">Any category</option>
                {categoryOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {collection === "proof-items" ? (
            <div className="space-y-1.5">
              <label htmlFor="filter-kind" className="block text-sm font-medium">
                Proof kind
              </label>
              <select
                id="filter-kind"
                name="kind"
                defaultValue={query.kind ?? ""}
                className="block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              >
                <option value="">Any kind</option>
                {PROOF_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {kind}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          <div className="flex flex-wrap items-end gap-3 sm:col-span-2 lg:col-span-1">
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
            >
              Apply filters
            </button>
            {hasFilters(query) ? (
              <Link href={clearHref} className={LINK_CLASS}>
                Clear
              </Link>
            ) : null}
          </div>
        </form>
      </section>

      {canCreate ? (
        <CreateContentForm
          collection={collection}
          action={createAction}
          categoryOptions={categoryOptions}
        />
      ) : null}

      {canOrder ? (
        <section
          aria-labelledby="order-heading"
          className="rounded-xl border border-border bg-card p-4"
        >
          <h2 id="order-heading" className="text-lg font-semibold">
            Published order
          </h2>
          <p className="mt-1 text-sm text-muted">
            Sending order publishes immediately for the whole collection. This is
            an Admin action and is separate from content versions.
          </p>
          {orderIssue ? (
            <p
              role="alert"
              className="mt-3 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
            >
              {orderIssue.message}
              {orderIssue.requestId ? (
                <span className="ml-1 font-mono text-xs">
                  ({orderIssue.requestId})
                </span>
              ) : null}
            </p>
          ) : null}
          {showOrder ? (
            <AdminActionForm
              action={reorderAction}
              submitLabel="Publish order"
              pendingLabel="Publishing order…"
              className="mt-4"
            >
              <ol className="space-y-2">
                {(orderItems ?? []).map((item, index) => (
                  <li
                    key={item.id}
                    className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-background p-2"
                  >
                    <span className="min-w-0 flex-1 break-all text-sm">
                      {item.label}
                    </span>
                    <input type="hidden" name="order_item_id" value={item.id} />
                    <label
                      htmlFor={`order-position-${item.id}`}
                      className="text-xs text-muted"
                    >
                      Position
                    </label>
                    <input
                      id={`order-position-${item.id}`}
                      name="order_position"
                      type="number"
                      min={0}
                      step={1}
                      defaultValue={index}
                      className="min-h-11 w-24 rounded-md border border-border bg-card px-2 py-1 text-sm"
                    />
                  </li>
                ))}
              </ol>
            </AdminActionForm>
          ) : null}
          {!orderIssue && (!orderItems || orderItems.length === 0) ? (
            <p className="mt-3 text-sm text-muted">
              There are no items to order yet.
            </p>
          ) : null}
        </section>
      ) : null}

      {role !== "Admin" && !meta.fixed ? (
        <p className="text-sm text-muted">
          Creating and editing drafts is open to Editors. Publishing, unpublishing,
          deleting and ordering require an Admin.
        </p>
      ) : null}

      <section aria-labelledby="content-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="content-items-heading" className="text-lg font-semibold">
            {meta.label}
          </h2>
          <p className="text-sm text-muted">
            {items.length} {items.length === 1 ? "item" : "items"} on this page
          </p>
        </div>

        {items.length === 0 ? (
          <p className="rounded-xl border border-border bg-card p-6 text-sm text-muted">
            No items match these filters.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[52rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    {meta.identityLabel}
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    State
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Last changed
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-b border-border last:border-0">
                    <td className="px-4 py-3 align-top">
                      <span className="break-all font-medium">
                        {rowLabel(item)}
                      </span>
                      <span className="mt-1 block font-mono text-xs text-muted">
                        {item.id}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex flex-wrap gap-1.5">
                        <Badge tone={item.draft_state === "in_review" ? "review" : "neutral"}>
                          {statusLabel(item.draft_state)}
                        </Badge>
                        <Badge tone={item.published_version_id ? "published" : "neutral"}>
                          {item.published_version_id ? "Published" : "Unpublished"}
                        </Badge>
                        {meta.approval === "client" ? (
                          <Badge tone={item.approval?.active ? "published" : "warning"}>
                            {approvalLabel(item.approval)}
                          </Badge>
                        ) : null}
                        {meta.approval === "legal" ? (
                          <Badge tone="warning">Admin legal approval gate</Badge>
                        ) : null}
                        {meta.approval === "product" ? (
                          <Badge tone="warning">UK approval gate</Badge>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3 align-top text-xs text-muted">
                      <span className="block">{formatDate(item.updated_at)}</span>
                      <span className="block">
                        {item.updated_by?.name ?? "Not recorded"}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex flex-wrap gap-3">
                        <Link
                          href={`/admin/content/${collection}/${item.id}`}
                          className={LINK_CLASS}
                        >
                          Edit
                        </Link>
                        <Link
                          href={`/admin/preview/${collection}/${item.id}`}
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

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            {query.cursor ? (
              <Link href={firstPageHref(collection, query)} className={LINK_CLASS}>
                Back to first page
              </Link>
            ) : null}
          </div>
          {nextCursor ? (
            <Link
              href={nextPageHref(collection, query, nextCursor)}
              className={LINK_CLASS}
            >
              Next page
            </Link>
          ) : (
            <p className="text-sm text-muted">End of list</p>
          )}
        </div>
      </section>
    </main>
  );
}
