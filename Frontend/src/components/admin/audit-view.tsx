import Link from "next/link";

import {
  AdminPageHeader,
  Badge,
  CursorPager,
  EmptyState,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import { safeAuditChanges, safeAuditSummary } from "@/lib/admin/audit-safety";
import type { components } from "@/lib/api/schema";
import {
  auditListHref,
  type AuditListQuery,
} from "@/lib/admin/filters";
import { formatDateTime } from "@/lib/admin/format";

type AuditEntry = components["schemas"]["AuditEntry"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

export function AuditView({
  items,
  nextCursor,
  query,
  notice,
  filterError,
}: {
  items: AuditEntry[];
  nextCursor: string | null;
  query: AuditListQuery;
  notice?: string | null;
  filterError?: string | null;
}) {
  const backHref = query.cursor
    ? auditListHref(query, { cursor: undefined })
    : undefined;
  const nextHref = nextCursor
    ? auditListHref(query, { cursor: nextCursor })
    : null;
  const hasFilters = Boolean(
    query.actorId ||
      query.entityType ||
      query.entityId ||
      query.from ||
      query.to,
  );

  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Audit"
        title="Audit log"
        description="Append-only staff activity within the 12-month retention window. Metadata only: no message contents, note bodies, raw email addresses, tokens, secrets, IP addresses or user agents."
        actions={<Badge tone="warning">Admin only</Badge>}
      />

      {notice ? <Notice message={notice} /> : null}

      {filterError ? (
        <p
          role="alert"
          className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
        >
          {filterError}
        </p>
      ) : null}

      <section
        aria-labelledby="audit-filters-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="audit-filters-heading" className="text-lg font-semibold">
          Filters
        </h2>
        <form
          method="get"
          className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <div className="space-y-1.5">
            <label htmlFor="audit-actor" className={LABEL_CLASS}>
              Actor id
            </label>
            <input
              id="audit-actor"
              name="actor_id"
              defaultValue={query.actorId ?? ""}
              className={`${INPUT_CLASS} font-mono`}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="audit-entity-type" className={LABEL_CLASS}>
              Entity type
            </label>
            <input
              id="audit-entity-type"
              name="entity_type"
              maxLength={100}
              defaultValue={query.entityType ?? ""}
              placeholder="enquiry, faq, media…"
              className={INPUT_CLASS}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="audit-entity-id" className={LABEL_CLASS}>
              Entity id
            </label>
            <input
              id="audit-entity-id"
              name="entity_id"
              defaultValue={query.entityId ?? ""}
              className={`${INPUT_CLASS} font-mono`}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="audit-from" className={LABEL_CLASS}>
              From
            </label>
            <input
              id="audit-from"
              name="from"
              type="date"
              defaultValue={query.from ?? ""}
              className={INPUT_CLASS}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="audit-to" className={LABEL_CLASS}>
              To
            </label>
            <input
              id="audit-to"
              name="to"
              type="date"
              defaultValue={query.to ?? ""}
              className={INPUT_CLASS}
            />
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
            >
              Apply filters
            </button>
            {hasFilters ? (
              <Link href={auditListHref({})} className={LINK_CLASS}>
                Clear
              </Link>
            ) : null}
          </div>
        </form>
        <p className="mt-3 text-xs text-muted">
          A start date earlier than the retention window is clamped by the API.
          Values in the metadata column are filtered by the API and again by this
          screen.
        </p>
      </section>

      <section aria-labelledby="audit-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="audit-items-heading" className="text-lg font-semibold">
            Entries
          </h2>
          <p className="text-sm text-muted">
            {items.length} {items.length === 1 ? "entry" : "entries"} on this page
          </p>
        </div>

        {items.length === 0 ? (
          <EmptyState>
            No audit entries match these filters in the retention window.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[64rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    When
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Action
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Entity
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actor
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Summary
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Metadata
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((entry) => {
                  const changes = safeAuditChanges(entry.changes);

                  return (
                    <tr
                      key={entry.id}
                      className="border-b border-border last:border-0 align-top"
                    >
                      <td className="px-4 py-3 text-xs text-muted">
                        {formatDateTime(entry.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        <span className="font-mono text-xs">{entry.action}</span>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        <span className="block">{entry.entity_type}</span>
                        <span className="mt-1 block font-mono break-all text-muted">
                          {entry.entity_id ?? "No entity id"}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {entry.actor?.name ?? "BFF or system"}
                      </td>
                      <td className="max-w-72 px-4 py-3 text-xs break-words">
                        {safeAuditSummary(entry.summary)}
                      </td>
                      <td className="px-4 py-3">
                        {changes.length === 0 ? (
                          <span className="text-xs text-muted">
                            No metadata
                          </span>
                        ) : (
                          <details>
                            <summary className="min-h-11 cursor-pointer text-xs font-medium">
                              {changes.length}{" "}
                              {changes.length === 1 ? "field" : "fields"}
                            </summary>
                            <dl className="mt-2 space-y-1 text-xs">
                              {changes.map((change) => (
                                <div
                                  key={change.key}
                                  className="grid grid-cols-[minmax(0,8rem)_1fr] gap-2"
                                >
                                  <dt className="font-mono break-all">
                                    {change.key}
                                  </dt>
                                  <dd className="break-all">{change.value}</dd>
                                </div>
                              ))}
                            </dl>
                          </details>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <CursorPager backHref={backHref} nextHref={nextHref} />
      </section>
    </main>
  );
}
