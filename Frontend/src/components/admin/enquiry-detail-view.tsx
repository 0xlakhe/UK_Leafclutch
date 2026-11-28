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
import { ENQUIRY_STATUSES } from "@/lib/admin/filters";
import {
  formatDateTime,
  isoToLondonLocal,
} from "@/lib/admin/format";

type EnquiryDetail = components["schemas"]["EnquiryDetail"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

export function EnquiryDetailView({
  enquiry,
  notice,
  updateAction,
  noteAction,
  deleteAction,
}: {
  enquiry: EnquiryDetail;
  notice?: string | null;
  updateAction: AdminFormAction;
  noteAction: AdminFormAction;
  deleteAction: AdminFormAction;
}) {
  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Enquiry"
        title={enquiry.name}
        description={`Received ${formatDateTime(enquiry.created_at)} · ${enquiry.service_label}`}
        actions={
          <>
            <Link href="/admin/enquiries" className={LINK_CLASS}>
              Back to enquiries
            </Link>
            <Badge
              tone={
                enquiry.status === "New"
                  ? "info"
                  : enquiry.status === "In progress"
                    ? "warning"
                    : "success"
              }
            >
              {enquiry.status}
            </Badge>
          </>
        }
      />

      {notice ? <Notice message={notice} /> : null}

      <section
        aria-labelledby="enquiry-details-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="enquiry-details-heading" className="text-lg font-semibold">
          Enquiry details
        </h2>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-3">
          <div>
            <dt className="font-medium text-muted">Name</dt>
            <dd className="mt-1">{enquiry.name}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Email</dt>
            <dd className="mt-1 break-all">
              <a href={`mailto:${enquiry.email}`} className={LINK_CLASS}>
                {enquiry.email}
              </a>
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Company</dt>
            <dd className="mt-1">{enquiry.company ?? "Not provided"}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Service</dt>
            <dd className="mt-1">{enquiry.service_label}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Source page</dt>
            <dd className="mt-1 font-mono text-xs break-all">
              {enquiry.source_page}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Consent notice</dt>
            <dd className="mt-1">
              {enquiry.consent_notice_version_label ?? "Not recorded"}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">First replied</dt>
            <dd className="mt-1">
              {enquiry.first_replied_at
                ? formatDateTime(enquiry.first_replied_at)
                : "Not recorded"}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Enquiry id</dt>
            <dd className="mt-1 font-mono text-xs break-all">{enquiry.id}</dd>
          </div>
        </dl>

        <div className="mt-6">
          <h3 className="text-sm font-medium">Message</h3>
          <p className="mt-2 rounded-md border border-border bg-background p-3 text-sm whitespace-pre-wrap break-words">
            {enquiry.message}
          </p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section
          aria-labelledby="enquiry-status-heading"
          className="rounded-xl border border-border bg-card p-4"
        >
          <h2 id="enquiry-status-heading" className="text-lg font-semibold">
            Status and first reply
          </h2>
          <AdminActionForm
            action={updateAction}
            submitLabel="Save enquiry"
            pendingLabel="Saving enquiry…"
            className="mt-4"
          >
            <div className="space-y-1.5">
              <label htmlFor="enquiry-status-edit" className={LABEL_CLASS}>
                Status
              </label>
              <select
                id="enquiry-status-edit"
                name="status"
                defaultValue={enquiry.status}
                className={INPUT_CLASS}
              >
                {ENQUIRY_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="enquiry-first-reply" className={LABEL_CLASS}>
                First replied (Europe/London)
              </label>
              <input
                id="enquiry-first-reply"
                name="first_replied_at"
                type="datetime-local"
                defaultValue={isoToLondonLocal(enquiry.first_replied_at)}
                className={INPUT_CLASS}
              />
              <p className="text-xs text-muted">
                Leave blank to clear the first-reply time. It cannot be before
                the enquiry was received.
              </p>
            </div>
          </AdminActionForm>
        </section>

        <section
          aria-labelledby="enquiry-note-heading"
          className="rounded-xl border border-border bg-card p-4"
        >
          <h2 id="enquiry-note-heading" className="text-lg font-semibold">
            Add an internal note
          </h2>
          <p className="mt-1 text-sm text-muted">
            Notes are internal. They never appear on the public site and are
            excluded from audit metadata.
          </p>
          <AdminActionForm
            action={noteAction}
            submitLabel="Add note"
            pendingLabel="Adding note…"
            className="mt-4"
          >
            <div className="space-y-1.5">
              <label htmlFor="enquiry-note-body" className={LABEL_CLASS}>
                Note
              </label>
              <textarea
                id="enquiry-note-body"
                name="body"
                rows={4}
                maxLength={5000}
                required
                className={INPUT_CLASS}
              />
            </div>
          </AdminActionForm>
        </section>
      </div>

      <section
        aria-labelledby="enquiry-notes-heading"
        className="space-y-3"
      >
        <h2 id="enquiry-notes-heading" className="text-lg font-semibold">
          Notes
        </h2>
        {enquiry.notes && enquiry.notes.length > 0 ? (
          <ol className="space-y-3">
            {enquiry.notes.map((note) => (
              <li
                key={note.id}
                className="rounded-xl border border-border bg-card p-4 text-sm"
              >
                <p className="whitespace-pre-wrap break-words">{note.body}</p>
                <p className="mt-2 text-xs text-muted">
                  {note.author?.name ?? "Not recorded"} ·{" "}
                  {formatDateTime(note.created_at)}
                </p>
              </li>
            ))}
          </ol>
        ) : (
          <p className="rounded-xl border border-border bg-card p-6 text-sm text-muted">
            No internal notes yet.
          </p>
        )}
      </section>

      <section
        aria-labelledby="enquiry-delete-heading"
        className="rounded-xl border border-red-300 bg-card p-4 dark:border-red-900"
      >
        <h2 id="enquiry-delete-heading" className="text-lg font-semibold">
          Hard delete
        </h2>
        <p className="mt-1 text-sm text-muted">
          A hard delete removes the enquiry and its notes immediately and ends
          the 24-month retention period. This cannot be undone.
        </p>
        <AdminActionForm
          action={deleteAction}
          submitLabel="Hard-delete enquiry"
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
              I confirm this enquiry should be permanently deleted now.
            </span>
          </label>
        </AdminActionForm>
      </section>
    </main>
  );
}
