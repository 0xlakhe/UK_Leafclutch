import Link from "next/link";

import {
  AdminPageHeader,
  Badge,
  CursorPager,
  EmptyState,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import type { components } from "@/lib/api/schema";
import {
  ENQUIRY_STATUSES,
  enquiryExportHref,
  enquiryListHref,
  type EnquiryListQuery,
} from "@/lib/admin/filters";
import { formatDateTime } from "@/lib/admin/format";

type EnquiryDetail = components["schemas"]["EnquiryDetail"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

function statusTone(status: EnquiryDetail["status"]) {
  if (status === "New") {
    return "info" as const;
  }

  return status === "In progress" ? ("warning" as const) : ("success" as const);
}

export function EnquiriesListView({
  items,
  nextCursor,
  query,
  notice,
  filterError,
}: {
  items: EnquiryDetail[];
  nextCursor: string | null;
  query: EnquiryListQuery;
  notice?: string | null;
  filterError?: string | null;
}) {
  const backHref = query.cursor
    ? enquiryListHref(query, { cursor: undefined })
    : undefined;
  const nextHref = nextCursor
    ? enquiryListHref(query, { cursor: nextCursor })
    : null;
  const hasFilters = Boolean(
    query.status || query.q || query.from || query.to,
  );

  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Enquiries"
        title="Enquiry queue"
        description="Personal data from the public enquiry form. Handle it only for the enquiry, and remember that a hard delete ends the 24-month retention period."
        actions={
          <>
            <Badge tone="warning">Admin only</Badge>
            <a href={enquiryExportHref(query)} className={LINK_CLASS}>
              Export CSV
            </a>
          </>
        }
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
        aria-labelledby="enquiry-filters-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="enquiry-filters-heading" className="text-lg font-semibold">
          Filters
        </h2>
        <form
          method="get"
          className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <div className="space-y-1.5">
            <label htmlFor="enquiry-status" className={LABEL_CLASS}>
              Status
            </label>
            <select
              id="enquiry-status"
              name="status"
              defaultValue={query.status ?? ""}
              className={INPUT_CLASS}
            >
              <option value="">Any status</option>
              {ENQUIRY_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="enquiry-q" className={LABEL_CLASS}>
              Search
            </label>
            <input
              id="enquiry-q"
              name="q"
              type="search"
              maxLength={200}
              defaultValue={query.q ?? ""}
              placeholder="Name, email or company"
              className={INPUT_CLASS}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="enquiry-from" className={LABEL_CLASS}>
              Received from
            </label>
            <input
              id="enquiry-from"
              name="from"
              type="date"
              defaultValue={query.from ?? ""}
              className={INPUT_CLASS}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="enquiry-to" className={LABEL_CLASS}>
              Received to
            </label>
            <input
              id="enquiry-to"
              name="to"
              type="date"
              defaultValue={query.to ?? ""}
              className={INPUT_CLASS}
            />
          </div>

          <div className="flex flex-wrap items-end gap-3 sm:col-span-2 lg:col-span-1">
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
            >
              Apply filters
            </button>
            {hasFilters ? (
              <Link href={enquiryListHref({})} className={LINK_CLASS}>
                Clear
              </Link>
            ) : null}
          </div>
        </form>
        <p className="mt-3 text-xs text-muted">
          Date filters use UTC days. The CSV export uses these filters and is
          audited with a row count only; the search term is never written to the
          audit row.
        </p>
      </section>

      <section aria-labelledby="enquiry-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="enquiry-items-heading" className="text-lg font-semibold">
            Enquiries
          </h2>
          <p className="text-sm text-muted">
            {items.length} {items.length === 1 ? "enquiry" : "enquiries"} on this
            page
          </p>
        </div>

        {items.length === 0 ? (
          <EmptyState>
            No enquiries match these filters. A new public enquiry appears here
            with the status New.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[56rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Received
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Enquiry
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Service
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    First reply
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
                    <td className="px-4 py-3 align-top text-xs text-muted">
                      {formatDateTime(item.created_at)}
                    </td>
                    <td className="px-4 py-3 align-top">
                      <span className="block font-medium">{item.name}</span>
                      <span className="block text-xs text-muted">
                        {item.company ?? "No company"}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top text-xs">
                      {item.service_label}
                    </td>
                    <td className="px-4 py-3 align-top">
                      <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                    </td>
                    <td className="px-4 py-3 align-top text-xs">
                      {item.first_replied_at ? (
                        formatDateTime(item.first_replied_at)
                      ) : (
                        <span className="text-muted">Not replied</span>
                      )}
                    </td>
                    <td className="px-4 py-3 align-top">
                      <Link
                        href={`/admin/enquiries/${item.id}`}
                        className={LINK_CLASS}
                      >
                        Open
                      </Link>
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
        Enquiries are retained for 24 months and then hard-deleted. Do not copy
        message contents, notes or email addresses into email, chat or any log.
      </p>
    </main>
  );
}
