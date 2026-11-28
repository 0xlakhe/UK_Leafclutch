import Link from "next/link";

import { AdminActionForm } from "@/components/admin/admin-action-form";
import {
  AdminPageHeader,
  Badge,
  CursorPager,
  EmptyState,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import type { components } from "@/lib/api/schema";
import type {
  AdminActionState,
  AdminFormAction,
} from "@/lib/admin/action-state";
import { canRole, type UserRole } from "@/lib/admin/collections";
import {
  approvalListHref,
  type ApprovalListQuery,
} from "@/lib/admin/filters";
import {
  approvalState,
  approvalStateLabel,
  formatDate,
  formatDateTime,
  todayInLondon,
} from "@/lib/admin/format";
import type { ApprovalOptions } from "@/lib/admin/service-data";

type Approval = components["schemas"]["Approval"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

function subjectHref(approval: Approval): string {
  return approval.project_version_id
    ? approvalListHref(
        {},
        { projectVersionId: approval.project_version_id },
      )
    : approvalListHref(
        {},
        { proofItemVersionId: approval.proof_item_version_id ?? undefined },
      );
}

function subjectLabel(approval: Approval): string {
  return approval.project_version_id
    ? "Project version"
    : "Proof-item version";
}

function subjectId(approval: Approval): string {
  return (
    approval.project_version_id ??
    approval.proof_item_version_id ??
    "Not recorded"
  );
}

export function ApprovalsView({
  role,
  items,
  nextCursor,
  query,
  options,
  notice,
  recordAction,
  revokeAction,
}: {
  role: UserRole;
  items: Approval[];
  nextCursor: string | null;
  query: ApprovalListQuery;
  options: ApprovalOptions;
  notice?: string | null;
  recordAction: AdminFormAction;
  revokeAction: (
    id: string,
    state: AdminActionState,
    formData: FormData,
  ) => Promise<AdminActionState>;
}) {
  const canManage = canRole(role, "approve");
  const today = todayInLondon();
  const backHref = query.cursor
    ? approvalListHref(query, { cursor: undefined })
    : undefined;
  const nextHref = nextCursor
    ? approvalListHref(query, { cursor: nextCursor })
    : null;
  const hasFilters = Boolean(
    query.status || query.projectVersionId || query.proofItemVersionId,
  );

  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Approvals"
        title="Client proof approvals"
        description="Version-scoped client approvals for projects and proof items. Publishing or rolling back a version needs an active, unexpired approval; the evidence is private media."
        actions={<Badge tone="warning">Admin only</Badge>}
      />

      {notice ? <Notice message={notice} /> : null}

      <section
        aria-labelledby="approval-filters-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="approval-filters-heading" className="text-lg font-semibold">
          Filters
        </h2>
        <form
          method="get"
          className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <div className="space-y-1.5">
            <label htmlFor="approval-status" className={LABEL_CLASS}>
              State
            </label>
            <select
              id="approval-status"
              name="status"
              defaultValue={query.status ?? ""}
              className={INPUT_CLASS}
            >
              <option value="">Any state</option>
              <option value="active">Active</option>
              <option value="expired">Expired</option>
              <option value="revoked">Revoked</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="approval-project-version" className={LABEL_CLASS}>
              Project version id
            </label>
            <input
              id="approval-project-version"
              name="project_version_id"
              defaultValue={query.projectVersionId ?? ""}
              className={`${INPUT_CLASS} font-mono`}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="approval-proof-version" className={LABEL_CLASS}>
              Proof-item version id
            </label>
            <input
              id="approval-proof-version"
              name="proof_item_version_id"
              defaultValue={query.proofItemVersionId ?? ""}
              className={`${INPUT_CLASS} font-mono`}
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
              <Link href={approvalListHref({})} className={LINK_CLASS}>
                Clear
              </Link>
            ) : null}
          </div>
        </form>
      </section>

      <section
        aria-labelledby="approval-record-heading"
        className="rounded-xl border border-border bg-card p-4"
      >
        <h2 id="approval-record-heading" className="text-lg font-semibold">
          Record an approval
        </h2>
        <p className="mt-1 text-sm text-muted">
          Recording a new approval revokes the previous unrevoked record for the
          same version. Evidence must be live private media. The client
          representative&apos;s name is not written to the audit log.
        </p>

        {options.media.length === 0 ? (
          <p
            role="alert"
            className="mt-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          >
            {options.mediaComplete
              ? "No private evidence is available. Upload a PDF with private visibility in Media before recording an approval."
              : "Private evidence could not be listed. Open Media to check that a private PDF exists, then retry."}
          </p>
        ) : (
          <AdminActionForm
            action={recordAction}
            submitLabel="Record approval"
            pendingLabel="Recording approval…"
            className="mt-4 grid gap-4 sm:grid-cols-2"
          >
            <div className="space-y-1.5">
              <label htmlFor="approval-project" className={LABEL_CLASS}>
                Project version
              </label>
              <select
                id="approval-project"
                name="project_version_id"
                defaultValue=""
                className={INPUT_CLASS}
              >
                <option value="">Not a project version</option>
                {options.projectVersions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="approval-proof" className={LABEL_CLASS}>
                Proof-item version
              </label>
              <select
                id="approval-proof"
                name="proof_item_version_id"
                defaultValue=""
                className={INPUT_CLASS}
              >
                <option value="">Not a proof-item version</option>
                {options.proofItemVersions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <p className="text-xs text-muted sm:col-span-2">
              Choose exactly one version. The list holds the current draft and
              published version of each item
              {options.versionsComplete
                ? ""
                : "; it is incomplete, so use an older version id below if needed"}
              .
            </p>

            <details className="sm:col-span-2">
              <summary className="min-h-11 cursor-pointer text-sm font-medium">
                Older version ids
              </summary>
              <div className="mt-3 grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label
                    htmlFor="approval-project-manual"
                    className={LABEL_CLASS}
                  >
                    Older project version id
                  </label>
                  <input
                    id="approval-project-manual"
                    name="project_version_manual"
                    className={`${INPUT_CLASS} font-mono`}
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="approval-proof-manual"
                    className={LABEL_CLASS}
                  >
                    Older proof-item version id
                  </label>
                  <input
                    id="approval-proof-manual"
                    name="proof_item_version_manual"
                    className={`${INPUT_CLASS} font-mono`}
                  />
                </div>
              </div>
            </details>

            <div className="space-y-1.5">
              <label htmlFor="approval-by" className={LABEL_CLASS}>
                Client representative
              </label>
              <input
                id="approval-by"
                name="approved_by"
                required
                maxLength={200}
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="approval-evidence" className={LABEL_CLASS}>
                Private evidence
              </label>
              <select
                id="approval-evidence"
                name="evidence_media_id"
                defaultValue=""
                required
                className={INPUT_CLASS}
              >
                <option value="">Choose private media</option>
                {options.media.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="approval-on" className={LABEL_CLASS}>
                Approved on
              </label>
              <input
                id="approval-on"
                name="approved_on"
                type="date"
                required
                defaultValue={today}
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="approval-expires" className={LABEL_CLASS}>
                Expires on (optional)
              </label>
              <input
                id="approval-expires"
                name="expires_on"
                type="date"
                className={INPUT_CLASS}
              />
              <p className="text-xs text-muted">
                Expiry uses the Europe/London civil date. Leave blank for no
                expiry.
              </p>
            </div>
          </AdminActionForm>
        )}
      </section>

      <section aria-labelledby="approval-items-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="approval-items-heading" className="text-lg font-semibold">
            Approvals
          </h2>
          <p className="text-sm text-muted">
            {items.length} {items.length === 1 ? "approval" : "approvals"} on this
            page
          </p>
        </div>

        {items.length === 0 ? (
          <EmptyState>
            No approvals match these filters. Record an approval above when a
            client signs off a project or proof version.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[64rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Version
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Client
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Approved
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Expiry
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    State
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Evidence
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const state = approvalState(item);

                  return (
                    <tr
                      key={item.id}
                      className="border-b border-border last:border-0"
                    >
                      <td className="px-4 py-3 align-top">
                        <span className="block text-xs text-muted">
                          {subjectLabel(item)}
                        </span>
                        <Link
                          href={subjectHref(item)}
                          className="mt-1 block font-mono text-xs break-all underline underline-offset-4"
                        >
                          {subjectId(item)}
                        </Link>
                      </td>
                      <td className="px-4 py-3 align-top">
                        {item.approved_by}
                      </td>
                      <td className="px-4 py-3 align-top text-xs">
                        {formatDate(item.approved_on)}
                      </td>
                      <td className="px-4 py-3 align-top text-xs">
                        {item.expires_on ? (
                          formatDate(item.expires_on)
                        ) : (
                          <span className="text-muted">No expiry</span>
                        )}
                      </td>
                      <td className="px-4 py-3 align-top">
                        <Badge
                          tone={
                            state === "active"
                              ? "success"
                              : state === "revoked"
                                ? "danger"
                                : "warning"
                          }
                        >
                          {approvalStateLabel(state)}
                        </Badge>
                        {state === "active" && item.expires_on ? (
                          <span className="mt-1 block text-xs text-muted">
                            Valid to {item.expires_on}
                          </span>
                        ) : null}
                        {state === "expired" ? (
                          <span className="mt-1 block text-xs text-muted">
                            Record a new approval to publish.
                          </span>
                        ) : null}
                        {item.revoked_at ? (
                          <span className="mt-1 block text-xs text-muted">
                            {formatDateTime(item.revoked_at)}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 align-top">
                        <Link
                          href={`/admin/media/${item.evidence_media_id}`}
                          className={LINK_CLASS}
                        >
                          Private evidence
                        </Link>
                      </td>
                      <td className="px-4 py-3 align-top">
                        {canManage && state === "active" ? (
                          <AdminActionForm
                            action={revokeAction.bind(null, item.id)}
                            submitLabel="Revoke"
                            pendingLabel="Revoking…"
                          >
                            <p className="text-xs text-muted">
                              Revoking blocks publishing this version until a new
                              approval is recorded.
                            </p>
                          </AdminActionForm>
                        ) : (
                          <span className="text-xs text-muted">
                            {state === "active"
                              ? "Admin required"
                              : "No action"}
                          </span>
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
